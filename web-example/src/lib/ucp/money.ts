// Money + units formatting. Single source of truth — components MUST NOT
// hand-format amounts. All UCP amounts are integers in ISO-4217 MINOR units;
// we divide by 10^exponent for display and render in lt-LT.

import type { Price, Total, Totals, UnitPrice } from "./types";

// ISO-4217 minor-unit exponents that differ from the default of 2.
const EXPONENTS: Record<string, number> = {
  JPY: 0,
  KRW: 0,
  CLP: 0,
  ISK: 0,
  HUF: 0,
  VND: 0,
  KWD: 3,
  BHD: 3,
  OMR: 3,
  TND: 3,
};

export function currencyExponent(currency: string): number {
  return EXPONENTS[currency.toUpperCase()] ?? 2;
}

/** Convert minor units → major decimal (e.g. 1999, "EUR" → 19.99). */
export function toMajor(amount: number, currency: string): number {
  return amount / 10 ** currencyExponent(currency);
}

/** Convert major decimal → minor-unit integer (for price filters). */
export function toMinor(major: number, currency: string): number {
  return Math.round(major * 10 ** currencyExponent(currency));
}

/** Format a bare minor-unit amount with explicit currency, in lt-LT. */
export function formatAmount(amount: number, currency: string): string {
  const digits = currencyExponent(currency);
  return new Intl.NumberFormat("lt-LT", {
    style: "currency",
    currency,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(toMajor(amount, currency));
}

/** Format a catalog Price object ({amount, currency}). */
export function formatPrice(p: Price): string {
  return formatAmount(p.amount, p.currency);
}

/**
 * Format a variant unit_price as "2,67 €/100 g" (or "/kg" when reference is 1).
 * The amount is precomputed by the merchant per the reference quantity.
 */
export function formatUnitPrice(up: UnitPrice): string {
  const price = formatAmount(up.amount, up.currency);
  const refValue = up.reference.value;
  const refUnit = up.reference.unit;
  const ref = refValue === 1 ? refUnit : `${refValue} ${refUnit}`;
  return `${price}/${ref}`;
}

// Lithuanian labels for the standard total types.
const TOTAL_LABELS: Record<string, string> = {
  subtotal: "Tarpinė suma",
  items_discount: "Prekių nuolaida",
  discount: "Nuolaida",
  fulfillment: "Pristatymas",
  tax: "PVM",
  fee: "Mokestis",
  total: "Iš viso",
};

// Vendor total lines share a suffix vocabulary across lt.epromo.* / lt.officeday.*.
const VENDOR_TOTAL_LABELS: Record<string, string> = {
  packaging_fee: "Pakavimo mokestis",
  debt_cover_fee: "Skolos dengimo mokestis",
  reservation_fee: "Rezervacijos mokestis",
  tare_fee: "Taros mokestis",
  adjustment: "Korekcija",
};

/** `lt.officeday.tare_fee` → "tare_fee"; a plain type is returned as-is. */
export function totalSuffix(type: string): string {
  const m = type.match(/^lt\.[a-z0-9]+\.(?:ucp[a-z0-9]*\.)?(.+)$/);
  return m ? m[1] : type;
}

export function totalLabel(t: Total): string {
  // A code-based discount line names its code in display_text ("Discount code X").
  if (t.type === "discount" && t.display_text) {
    const code = t.display_text.match(/discount code\s+(\S+)/i)?.[1];
    return code ? `Nuolaidos kodas ${code}` : t.display_text;
  }
  if (TOTAL_LABELS[t.type]) return TOTAL_LABELS[t.type];
  const suffix = totalSuffix(t.type);
  // Officeday's `additional_fee` (an ERP surcharge such as the media levy) is
  // named per surcharge in display_text — prefer the merchant's own name.
  if (suffix === "additional_fee") return t.display_text ?? "Papildomas mokestis";
  return VENDOR_TOTAL_LABELS[suffix] ?? t.display_text ?? suffix;
}

/** Pull the single required `subtotal` / `total` rows from a totals array. */
export function getTotal(totals: Totals): Total | undefined {
  return totals.find((t) => t.type === "total");
}

export function getSubtotal(totals: Totals): Total | undefined {
  return totals.find((t) => t.type === "subtotal");
}

/** Currency for a totals array is carried on the parent object; pass it in. */
export function formatTotal(t: Total, currency: string): string {
  return formatAmount(t.amount, currency);
}

/** Savings (positive minor units) when list price exceeds current price. */
export function savings(current: Price, list?: Price): number {
  if (!list || list.currency !== current.currency) return 0;
  return Math.max(0, list.amount - current.amount);
}

export function discountPercent(current: Price, list?: Price): number {
  if (!list || list.amount <= 0 || list.amount <= current.amount) return 0;
  return Math.round(((list.amount - current.amount) / list.amount) * 100);
}
