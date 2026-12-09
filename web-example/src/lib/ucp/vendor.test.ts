import { describe, expect, it } from "vitest";
import { isPromotionalGift, orderConstraintsOf, orderNumberOf, paymentOf, vendorContextOf } from "./vendor";
import { totalLabel, totalSuffix } from "./money";
import { isBlockingMessage, splitMessages } from "./messages";

describe("vendor-namespaced reads", () => {
  it("reads the same shape under either namespace", () => {
    const epromo = { "lt.epromo.order_constraints": { satisfied: false } };
    const officeday = { "lt.officeday.order_constraints": { satisfied: true } };
    expect(orderConstraintsOf(epromo, "lt.epromo")?.satisfied).toBe(false);
    expect(orderConstraintsOf(officeday, "lt.officeday")?.satisfied).toBe(true);
    expect(orderConstraintsOf(epromo, "lt.officeday")).toBeUndefined();
  });

  it("reads order number, payment and context", () => {
    const o = {
      "lt.officeday.order_number": "PLT00012345",
      "lt.officeday.payment": { status: "settled" },
      "lt.officeday.context": { context_id: "ctx_chan_1", type: "b2b" },
    };
    expect(orderNumberOf(o, "lt.officeday")).toBe("PLT00012345");
    expect(paymentOf(o, "lt.officeday")?.status).toBe("settled");
    expect(vendorContextOf(o, "lt.officeday")?.type).toBe("b2b");
  });

  it("flags Officeday promotional gifts", () => {
    const gift = { item: { id: "X" }, quantity: 1, "lt.officeday.promotional_gift": true };
    expect(isPromotionalGift(gift, "lt.officeday")).toBe(true);
    expect(isPromotionalGift({ item: { id: "Y" }, quantity: 1 }, "lt.officeday")).toBe(false);
  });
});

describe("total labels", () => {
  it("strips either vendor namespace (incl. a sandbox host's entity namespace)", () => {
    expect(totalSuffix("lt.epromo.tare_fee")).toBe("tare_fee");
    expect(totalSuffix("lt.officeday.tare_fee")).toBe("tare_fee");
    expect(totalSuffix("lt.officeday.ucpsandbox.gift_cards")).toBe("gift_cards");
    expect(totalSuffix("total")).toBe("total");
  });

  it("labels vendor lines in Lithuanian, additional_fee by its merchant name", () => {
    expect(totalLabel({ type: "lt.officeday.tare_fee", amount: 0 })).toBe("Taros mokestis");
    expect(
      totalLabel({ type: "lt.officeday.additional_fee", amount: 12, display_text: "Laikmenos mokestis" }),
    ).toBe("Laikmenos mokestis");
    expect(totalLabel({ type: "discount", amount: -160, display_text: "Discount code WELCOME10" })).toBe(
      "Nuolaidos kodas WELCOME10",
    );
    expect(totalLabel({ type: "discount", amount: -160 })).toBe("Nuolaida");
  });
});

describe("Officeday message classification", () => {
  it("never treats discount-code or handoff messages as blockers", () => {
    const msgs = [
      { type: "error" as const, code: "lt.officeday.discount_code_invalid", content: "nope" },
      { type: "info" as const, code: "lt.officeday.storefront_checkout_required", severity: "requires_buyer_input" },
      { type: "info" as const, code: "lt.officeday.delivery_day_required", severity: "requires_buyer_input" },
      { type: "warning" as const, code: "lt.officeday.min_order_not_met", severity: "requires_buyer_input" },
    ];
    expect(isBlockingMessage(msgs[0])).toBe(false);
    expect(isBlockingMessage(msgs[1])).toBe(false);
    expect(isBlockingMessage(msgs[2])).toBe(true);
    expect(isBlockingMessage(msgs[3])).toBe(true);
    expect(splitMessages(msgs).blocking).toHaveLength(2);
  });
});
