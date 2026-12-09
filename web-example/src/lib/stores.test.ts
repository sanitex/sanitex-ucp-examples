import { describe, expect, it } from "vitest";
import { isStoreKey, splitStorePath, storeHref, STORES } from "./stores";

describe("store routing helpers", () => {
  it("builds in-store hrefs", () => {
    expect(storeHref("epromo")).toBe("/epromo");
    expect(storeHref("epromo", "/")).toBe("/epromo");
    expect(storeHref("officeday", "/cart")).toBe("/officeday/cart");
    expect(storeHref("officeday", "search?q=a")).toBe("/officeday/search?q=a");
  });

  it("splits a prefixed path into store + rest", () => {
    expect(splitStorePath("/officeday")).toEqual({ store: "officeday", rest: "/" });
    expect(splitStorePath("/officeday/")).toEqual({ store: "officeday", rest: "/" });
    expect(splitStorePath("/epromo/checkout/abc")).toEqual({ store: "epromo", rest: "/checkout/abc" });
    expect(splitStorePath("/")).toBeNull();
    expect(splitStorePath("/cart")).toBeNull();
    expect(splitStorePath("/callback")).toBeNull();
  });

  it("knows the store keys", () => {
    expect(isStoreKey("epromo")).toBe(true);
    expect(isStoreKey("officeday")).toBe(true);
    expect(isStoreKey("shop")).toBe(false);
    expect(isStoreKey(null)).toBe(false);
  });

  it("each store declares its vendor namespace consistently", () => {
    expect(STORES.epromo.vendorNs).toBe("lt.epromo");
    expect(STORES.officeday.vendorNs).toBe("lt.officeday");
    expect(STORES.officeday.allowsGuest).toBe(true);
    expect(STORES.epromo.allowsGuest).toBe(false);
  });
});
