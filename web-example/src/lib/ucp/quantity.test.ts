import { describe, expect, it } from "vitest";
import { describeRevision, firstBuyable, quantityRule, refusalText, resolveQuantity, stepOffset } from "./quantity";
import type { Variant } from "./types";

const variant = (metadata: Record<string, unknown>, increment?: number) =>
  ({ id: "V", title: "", description: {}, price: { amount: 0, currency: "EUR" }, metadata, quantity_unit: increment ? { increment } : undefined }) as unknown as Variant;

describe("quantity rule", () => {
  it("reads the minimum and the step, preferring the standard quantity_unit", () => {
    expect(quantityRule(variant({ minimum_quantity: 24, quantity_increment: 24 }))).toEqual({ min: 24, step: 24 });
    expect(quantityRule(variant({ quantity_increment: 6 }, 9))).toEqual({ min: 1, step: 9 });
    expect(quantityRule(variant({}))).toEqual({ min: 1, step: 1 });
  });

  it("lets a fixed pack with a fractional size be ordered one pack at a time", () => {
    const box = quantityRule(variant({ minimum_quantity: 7.5, quantity_increment: 7.5, measure_unit: "kg" }));
    expect(box).toEqual({ min: 8, step: 1, unit: "kg", pack: 7.5 });
    expect(firstBuyable(box)).toBe(8);
    expect(quantityRule(variant({ minimum_quantity: 2.5, quantity_increment: 2.5 }))).toEqual({ min: 3, step: 1, unit: "kg", pack: 2.5 });
  });

  it("lets weighed goods move by the whole kg from the first weight the merchant sells", () => {
    const bananas = quantityRule(variant({ minimum_quantity: 2.016, quantity_increment: 0.504, variable_weight: true, measure_unit: "kg" }));
    expect(bananas).toEqual({ min: 2, step: 1, unit: "kg" });
    expect(resolveQuantity(10, bananas)).toBe(10);
    expect(quantityRule(variant({ minimum_quantity: 1.8, quantity_increment: 0.9, variable_weight: true }))).toEqual({ min: 2, step: 1, unit: "kg" });
    expect(quantityRule(variant({ quantity_increment: 2, variable_weight: true }))).toEqual({ min: 2, step: 2, unit: "kg" });
  });

  it("resolves a typed number like the storefront: minimum, then nearest multiple, ties up", () => {
    const box = { min: 24, step: 24 };
    expect(resolveQuantity(12, box)).toBe(24);
    expect(resolveQuantity(49, box)).toBe(48);
    expect(resolveQuantity(60, box)).toBe(72);
    expect(resolveQuantity(0, box)).toBe(24);
    expect(resolveQuantity(15, { min: 1, step: 9 })).toBe(18);
    expect(resolveQuantity(10, { min: 10, step: 9 })).toBe(10);
    expect(resolveQuantity(12, { min: 10, step: 9 })).toBe(10);
    expect(firstBuyable({ min: 10, step: 9 })).toBe(10);
  });

  it("caps to the stock at a whole multiple", () => {
    expect(resolveQuantity(100, { min: 24, step: 24 }, 60)).toBe(48);
  });
});

describe("a minimum off its step", () => {
  const rule = quantityRule(variant({ minimum_quantity: 3, quantity_increment: 2 }, 2));

  it("is sold from the minimum up: 3, 5, 7", () => {
    expect(stepOffset(rule)).toBe(1);
    expect(firstBuyable(rule)).toBe(3);
    expect(resolveQuantity(3, rule)).toBe(3);
    expect(resolveQuantity(5, rule)).toBe(5);
    expect(resolveQuantity(4, rule)).toBe(5);
    expect(resolveQuantity(6, rule)).toBe(7);
    expect(resolveQuantity(1, rule)).toBe(3);
    expect(resolveQuantity(0, rule)).toBe(3);
  });

  it("caps to the stock on the same steps", () => {
    expect(resolveQuantity(20, rule, 10)).toBe(9);
    expect(resolveQuantity(20, rule, 9)).toBe(9);
  });

  it("keeps plain multiples when the minimum is on the step or not above it", () => {
    expect(stepOffset({ min: 24, step: 24 })).toBe(0);
    expect(stepOffset({ min: 6, step: 3 })).toBe(0);
    expect(stepOffset({ min: 2, step: 3 })).toBe(0);
    expect(firstBuyable({ min: 2, step: 3 })).toBe(3);
    expect(stepOffset({ min: 1, step: 1 })).toBe(0);
  });
});

describe("revision notices", () => {
  it("names the merchant's reason from its message code", () => {
    const msg = (code: string) => [{ type: "warning" as const, code, path: "$.line_items[?(@.id=='li_V')].quantity" }];
    expect(describeRevision(49, 48, msg("quantity_increment_revised"), "V")).toContain("pakuotėmis");
    expect(describeRevision(12, 24, msg("quantity_adjusted"), "V")).toContain("padidintas iki 24");
    expect(describeRevision(72, 48, msg("quantity_adjusted"), "V")).toContain("sandėlyje");
    expect(describeRevision(48, 48, [], "V")).toBeUndefined();
    expect(describeRevision(5, 4, [], "V")).toBe("Pardavėjas pakeitė kiekį į 4 vnt.");
  });

  it("tells the real weight of a weighed line whose whole quantity did not change", () => {
    const msg = (code: string) => [{ type: "warning" as const, code, path: "$.line_items[?(@.id=='li_V')].quantity" }];
    expect(describeRevision(10, 10, msg("quantity_increment_revised"), "V", 10.08, "kg")).toContain("Įdėta 10,08 kg");
    expect(describeRevision(2, 2, msg("quantity_adjusted"), "V", 2.016, "kg")).toContain("padidintas iki 2,016 kg");
    expect(describeRevision(10, 10, [], "V", 10.08, "kg")).toBeUndefined();
    expect(describeRevision(10, 10, msg("quantity_increment_revised"), "V", 10, "kg")).toBeUndefined();
  });

  it("explains a refused line instead of calling it out of stock", () => {
    const refused = [{ type: "warning" as const, code: "lt.officeday.not_sold_to_private_buyers", content: "Item V is sold to companies only" }];
    expect(describeRevision(2, undefined, refused, "V")).toContain("tik verslo klientams");
    expect(refusalText("lt.officeday.not_sold_to_private_buyers")).toContain("tik verslo klientams");
    expect(refusalText("out_of_stock")).toBeUndefined();
  });

  it("says a product left out of the cart is ordered only through the account manager", () => {
    const left = [{ type: "warning" as const, code: "lt.epromo.order_through_manager", content: "Beef (V) can be ordered only through your account manager, so it was not added to the cart." }];
    expect(describeRevision(1, undefined, left, "V")).toBe("Šią prekę galima užsakyti tik per vadybininką — į krepšelį ji neįdėta.");
    expect(refusalText("lt.epromo.order_through_manager")).toBe("Šią prekę galima užsakyti tik per vadybininką.");
  });
});
