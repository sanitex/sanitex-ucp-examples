// The quantity rule a merchant publishes per variant, applied the way its own
// storefront applies it (Officeday's resolveProductAmount): raise to the
// minimum, then move to the nearest multiple of the step (ties go up). A
// fractional step keeps its real size at the merchant (one 7.5 kg box is
// 7.5 kg, shown as 8; bananas by 0.504 kg go 10 → 10.08 kg, shown as 10), so
// any whole quantity from the first one up is a quantity it accepts.

import type { Message, Variant } from "./types";

export interface QuantityRule {
  /** Smallest orderable quantity (`metadata.minimum_quantity`), whole. */
  min: number;
  /** Quantity step (`quantity_unit.increment`, else `metadata.quantity_increment`), whole. */
  step: number;
  /** Set for a fractional step or weighed goods: the unit the whole quantity counts ("kg"). */
  unit?: string;
  /** A fixed pack with a fractional size (a 7.5 kg box): that size, for the hint. */
  pack?: number;
}

export const NO_RULE: QuantityRule = { min: 1, step: 1 };

export function quantityRule(variant: Variant): QuantityRule {
  const meta = (variant.metadata ?? {}) as {
    minimum_quantity?: number; quantity_increment?: number; variable_weight?: boolean; measure_unit?: string;
  };
  const increment = variant.quantity_unit?.increment ?? meta.quantity_increment;
  const fractional = typeof increment === "number" && increment > 0 && !Number.isInteger(increment);
  if (meta.variable_weight || fractional) return realStepRule(meta.minimum_quantity, increment, meta.measure_unit, !meta.variable_weight);
  const step = typeof increment === "number" && increment > 1 ? increment : 1;
  const min = typeof meta.minimum_quantity === "number" && meta.minimum_quantity > 1
    ? Math.ceil(meta.minimum_quantity)
    : 1;
  return { min, step };
}

/** The first amount on the step, shown the way the merchant shows it (nearest whole, halves up). */
function realStepRule(minimum: number | undefined, increment: number | undefined, measureUnit: string | undefined, pack: boolean): QuantityRule {
  const real = typeof increment === "number" && increment > 0 ? increment : 1;
  const first = typeof minimum === "number" && minimum > 0 ? Math.ceil(minimum / real - 1e-9) * real : real;
  return {
    min: Math.max(1, Math.round(first)),
    step: Number.isInteger(real) ? real : 1,
    unit: measureUnit?.trim() || "kg",
    ...(pack && !Number.isInteger(real) ? { pack: real } : {}),
  };
}

/** True when the rule changes anything (a pack minimum or a step). */
export function hasRule(rule: QuantityRule): boolean {
  return rule.min > 1 || rule.step > 1;
}

const up = (n: number, step: number) => (n % step === 0 ? n : n - (n % step) + step);

/**
 * Where the steps start. The merchant sells a product whose minimum is
 * above its step and off it from the minimum up — 3 by 2 buys 3, 5, 7 and 4 is
 * refused — so the steps are counted from `min % step`. Every other rule uses
 * plain multiples of the step (offset 0).
 */
export function stepOffset(rule: QuantityRule): number {
  const { min, step } = rule;
  return min > step && Number.isInteger(min) && Number.isInteger(step) ? min % step : 0;
}

/** The first quantity the merchant sells: the minimum, on the step. */
export function firstBuyable(rule: QuantityRule): number {
  const offset = stepOffset(rule);
  return up(Math.max(1, rule.min) - offset, rule.step) + offset;
}

/** Any number a buyer typed, as the storefront would hold it. */
export function resolveQuantity(requested: number, rule: QuantityRule, max?: number): number {
  const { min, step } = rule;
  const offset = stepOffset(rule);
  let q = Number.isFinite(requested) && requested > 0 ? Math.floor(requested) : min;
  if (q < min) q = min;
  const rem = (q - offset) % step;
  let rounded = rem === 0 ? q : rem * 2 < step ? q - rem : q - rem + step;
  if (rounded < min) rounded = firstBuyable(rule);
  if (rounded <= 0) rounded = step;
  if (typeof max === "number" && max >= firstBuyable(rule) && rounded > max) rounded = max - ((max - offset) % step);
  return rounded;
}

/** The merchant message about one line, if it sent one. */
function lineMessage(messages: Message[] | undefined, variantId: string): Message | undefined {
  return (messages ?? []).find(
    (m) => m.path?.includes(`li_${variantId}`) || (m.content ?? "").includes(variantId),
  );
}

/**
 * What to tell the buyer when the merchant answered a write with a different
 * line than was asked for. The next read of the cart is already clean (the
 * corrected line was stored), so the write is the only moment to say it — and
 * the reason is the merchant's, read from its message code, never guessed.
 */
/** 10.08 → "10,08". */
export function formatQuantity(n: number): string {
  return n.toLocaleString("lt-LT", { maximumFractionDigits: 3 });
}

/** A line's quantity as the buyer should read it: the real weight when there is one ("10,08 kg"). */
export function shownQuantity(quantity: number, real: number | undefined, unit: string | undefined): string {
  return real != null ? `${formatQuantity(real)} ${unit ?? ""}`.trim() : `${quantity} ${unit ?? "vnt."}`;
}

export function describeRevision(
  requested: number,
  held: number | undefined,
  messages: Message[] | undefined,
  variantId: string,
  real?: number,
  unit?: string,
): string | undefined {
  const msg = lineMessage(messages, variantId);
  const code = msg?.code ?? "";
  if (held == null) {
    if (requested <= 0) return undefined;
    if (code.endsWith("not_sold_to_private_buyers")) return "Ši prekė parduodama tik verslo klientams — į krepšelį ji neįdėta.";
    if (code.endsWith("alcohol_not_allowed")) return "Alkoholis privatiems pirkėjams neparduodamas — į krepšelį jis neįdėtas.";
    if (code.endsWith("order_through_manager")) return "Šią prekę galima užsakyti tik per vadybininką — į krepšelį ji neįdėta.";
    if (code === "out_of_stock") return "Sandėlyje mažiau nei mažiausias parduodamas kiekis — prekė į krepšelį neįdėta.";
    return "Pardavėjas šios prekės į krepšelį nepriėmė.";
  }
  // A weighed line keeps its whole quantity (10) while the weight moves to the step (10.08 kg).
  const got = real ?? held;
  if (got === requested || (real != null && !code)) return undefined;
  const shown = shownQuantity(held, real, unit);
  if (code === "quantity_increment_revised") {
    return real != null
      ? `Įdėta ${shown} — kiekis parenkamas pagal prekės pakuotę, mokama už tikrą kiekį.`
      : `Kiekis pakeistas į ${shown} — prekė parduodama tik pakuotėmis.`;
  }
  if (code === "quantity_adjusted") {
    return got > requested
      ? `Kiekis padidintas iki ${shown} — mažesnio kiekio pardavėjas neparduoda.`
      : `Kiekis sumažintas iki ${shown} — tiek yra sandėlyje.`;
  }
  return `Pardavėjas pakeitė kiekį į ${shown}${shown.endsWith(".") ? "" : "."}`;
}

/** A refused write, in Lithuanian, by the merchant's error code. */
export function refusalText(code: string | undefined): string | undefined {
  if (!code) return undefined;
  if (code.endsWith("not_sold_to_private_buyers")) return "Ši prekė parduodama tik verslo klientams.";
  if (code.endsWith("alcohol_not_allowed")) return "Alkoholis privatiems pirkėjams neparduodamas.";
  if (code.endsWith("order_through_manager")) return "Šią prekę galima užsakyti tik per vadybininką.";
  return undefined;
}
