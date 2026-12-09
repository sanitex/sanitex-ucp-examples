import { describe, expect, it } from "vitest";
import {
  currencyExponent,
  discountPercent,
  formatAmount,
  formatPrice,
  formatUnitPrice,
  getSubtotal,
  getTotal,
  savings,
  toMajor,
  toMinor,
} from "./money";
import type { Totals } from "./types";

// Use   (non-breaking space) where Intl inserts it, and assert on the
// numeric/decimal core so the tests are locale-robust.

describe("minor-unit math", () => {
  it("knows currency exponents", () => {
    expect(currencyExponent("EUR")).toBe(2);
    expect(currencyExponent("JPY")).toBe(0);
    expect(currencyExponent("KWD")).toBe(3);
    expect(currencyExponent("xyz")).toBe(2); // unknown defaults to 2
  });

  it("converts minor <-> major", () => {
    expect(toMajor(1999, "EUR")).toBe(19.99);
    expect(toMajor(500, "JPY")).toBe(500); // exponent 0
    expect(toMinor(19.99, "EUR")).toBe(1999);
    expect(toMinor(500, "JPY")).toBe(500);
  });
});

describe("formatting", () => {
  it("formats EUR amounts in lt-LT (comma decimal, € suffix)", () => {
    const s = formatAmount(1999, "EUR");
    expect(s).toContain("19,99");
    expect(s).toContain("€");
  });

  it("formats a Price object", () => {
    expect(formatPrice({ amount: 250, currency: "EUR" })).toContain("2,50");
  });

  it("formats JPY with no decimals", () => {
    const s = formatAmount(500, "JPY");
    expect(s).toContain("500");
    expect(s).not.toContain(",00");
  });

  it("formats unit price with reference quantity", () => {
    const s = formatUnitPrice({
      amount: 267,
      currency: "EUR",
      measure: { value: 750, unit: "g" },
      reference: { value: 100, unit: "g" },
    });
    expect(s).toContain("2,67");
    expect(s).toContain("/100 g");
  });

  it("omits reference value of 1 (per-kg style)", () => {
    const s = formatUnitPrice({
      amount: 199,
      currency: "EUR",
      measure: { value: 1, unit: "kg" },
      reference: { value: 1, unit: "kg" },
    });
    expect(s).toContain("/kg");
    expect(s).not.toContain("/1 kg");
  });
});

describe("totals helpers", () => {
  const totals: Totals = [
    { type: "subtotal", amount: 1999, display_text: "Subtotal" },
    { type: "discount", amount: -200, display_text: "Promo" },
    { type: "fulfillment", amount: 500 },
    { type: "tax", amount: 150 },
    { type: "total", amount: 2449 },
  ];

  it("pulls the single subtotal and total rows", () => {
    expect(getSubtotal(totals)?.amount).toBe(1999);
    expect(getTotal(totals)?.amount).toBe(2449);
  });

  it("keeps discount amounts negative", () => {
    expect(totals.find((t) => t.type === "discount")?.amount).toBeLessThan(0);
  });
});

describe("savings / discount", () => {
  it("computes savings only when list > current and same currency", () => {
    expect(
      savings({ amount: 800, currency: "EUR" }, { amount: 1000, currency: "EUR" }),
    ).toBe(200);
    expect(
      savings({ amount: 800, currency: "EUR" }, { amount: 700, currency: "EUR" }),
    ).toBe(0);
    expect(
      savings({ amount: 800, currency: "EUR" }, { amount: 1000, currency: "USD" }),
    ).toBe(0);
  });

  it("computes discount percent", () => {
    expect(
      discountPercent({ amount: 800, currency: "EUR" }, { amount: 1000, currency: "EUR" }),
    ).toBe(20);
    expect(discountPercent({ amount: 800, currency: "EUR" })).toBe(0);
  });
});
