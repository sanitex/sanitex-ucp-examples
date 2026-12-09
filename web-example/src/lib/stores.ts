// The stores this example can front. One Next.js app serves several UCP
// merchants side by side — each under its own URL prefix (/epromo, /officeday)
// with its own OAuth client, discovery document, vendor namespace, session
// cookie and look. This module is PURE (no node/env imports) so it is safe to
// import from the edge middleware and from client components alike; the
// env-dependent parts (client ids, discovery URLs) live in lib/ucp/env.ts.

export const STORE_KEYS = ["epromo", "officeday"] as const;
export type StoreKey = (typeof STORE_KEYS)[number];

/** The store legacy (un-prefixed) URLs are redirected to. */
export const DEFAULT_STORE: StoreKey = "epromo";

export function isStoreKey(value: string | null | undefined): value is StoreKey {
  return !!value && (STORE_KEYS as readonly string[]).includes(value);
}

export interface StoreCategory {
  label: string;
  term: string;
  emoji: string;
}

export interface StoreMeta {
  key: StoreKey;
  /** Merchant brand name as shown to buyers ("ePromo", "Officeday"). */
  brand: string;
  /** Storefront host the merchant runs itself (for "open in …" links). */
  storefrontName: string;
  emoji: string;
  tagline: string;
  hero: { title: string; text: string; ctaQuery: string };
  /** Vendor extension namespace: totals types, constraints, payment status, … */
  vendorNs: "lt.epromo" | "lt.officeday";
  /** Catalog, cart and checkout work without a token (a "guest"). */
  allowsGuest: boolean;
  /** Exposes GET /ucp/account/credit (B2B credit line). */
  hasAccountCredit: boolean;
  /** Honours dev.ucp.shopping.discount (discount codes on cart + checkout). */
  hasDiscountCodes: boolean;
  /** Carts/checkouts carry a continue_url that opens the basket in the storefront. */
  hasStorefrontHandoff: boolean;
  homeQuery: string;
  searchPlaceholder: string;
  categories: StoreCategory[];
}

export const STORES: Record<StoreKey, StoreMeta> = {
  epromo: {
    key: "epromo",
    brand: "ePromo",
    storefrontName: "epromo.lt",
    emoji: "🥬",
    tagline: "HoReCa prekės iš ePromo sandėlio",
    hero: {
      title: "Šviežios HoReCa prekės jūsų virtuvei",
      text:
        "Daržovės, mėsa, žuvis, bakalėja ir viskas restoranui ar kavinei — didmeninėmis kainomis, pristatymas iš ePromo sandėlio.",
      ctaQuery: "agurkai",
    },
    vendorNs: "lt.epromo",
    allowsGuest: false,
    hasAccountCredit: true,
    hasDiscountCodes: false,
    hasStorefrontHandoff: false,
    homeQuery: "daržovės",
    searchPlaceholder: "Ieškoti prekių, pvz. „agurkai“",
    categories: [
      { label: "Daržovės", term: "daržovės", emoji: "🥬" },
      { label: "Vaisiai", term: "vaisiai", emoji: "🍎" },
      { label: "Mėsa", term: "mėsa", emoji: "🥩" },
      { label: "Žuvis", term: "žuvis", emoji: "🐟" },
      { label: "Pieno produktai", term: "pieno produktai", emoji: "🧀" },
      { label: "Bakalėja", term: "bakalėja", emoji: "🌾" },
      { label: "Šaldyti produktai", term: "šaldyti", emoji: "❄️" },
      { label: "Gėrimai", term: "gėrimai", emoji: "🥤" },
      { label: "Prieskoniai", term: "prieskoniai", emoji: "🧂" },
    ],
  },
  officeday: {
    key: "officeday",
    brand: "Officeday",
    storefrontName: "officeday.lt",
    emoji: "🖇️",
    tagline: "Biuro prekės iš Officeday",
    hero: {
      title: "Viskas jūsų biurui — vienoje vietoje",
      text:
        "Popierius, rašymo priemonės, biuro technika, kava ir higienos prekės — įmonėms sutartinėmis kainomis, privatiems pirkėjams su nuolaidų kodais.",
      ctaQuery: "popierius",
    },
    vendorNs: "lt.officeday",
    allowsGuest: true,
    hasAccountCredit: false,
    hasDiscountCodes: true,
    hasStorefrontHandoff: true,
    homeQuery: "popierius",
    searchPlaceholder: "Ieškoti prekių, pvz. „popierius A4“",
    categories: [
      { label: "Popierius", term: "popierius", emoji: "📄" },
      { label: "Rašymo priemonės", term: "rašiklis", emoji: "🖊️" },
      { label: "Segtuvai", term: "segtuvas", emoji: "📁" },
      { label: "Biuro technika", term: "spausdintuvas", emoji: "🖨️" },
      { label: "Kasetės", term: "kasetė", emoji: "🧃" },
      { label: "Kava ir arbata", term: "kava", emoji: "☕" },
      { label: "Higiena", term: "rankšluosčiai", emoji: "🧻" },
      { label: "Valymas", term: "valiklis", emoji: "🧽" },
      { label: "Baterijos", term: "baterijos", emoji: "🔋" },
    ],
  },
};

/** Build an in-store URL: storeHref("epromo", "/cart") → "/epromo/cart". */
export function storeHref(store: StoreKey, path = "/"): string {
  if (!path.startsWith("/")) path = `/${path}`;
  return path === "/" ? `/${store}` : `/${store}${path}`;
}

/** Split "/officeday/cart?x" into { store, rest: "/cart" } (rest excludes the query). */
export function splitStorePath(pathname: string): { store: StoreKey; rest: string } | null {
  const m = pathname.match(/^\/([^/]+)(\/.*)?$/);
  if (!m || !isStoreKey(m[1])) return null;
  return { store: m[1], rest: m[2] && m[2] !== "/" ? m[2] : "/" };
}
