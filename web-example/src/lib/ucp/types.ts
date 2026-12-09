// TypeScript types mirroring the UCP 2026-04-08 shopping schemas EXACTLY,
// plus the merchants' vendor extensions (lt.epromo.* / lt.officeday.*). Field
// shapes deliberately differ per capability — money is the canonical example
// and is annotated at each use.
//
// Vendor-namespaced keys are NOT declared as fixed properties: both merchants
// publish the same shapes under their own namespace, so they are read through
// lib/ucp/vendor.ts with the store's namespace (the objects carry an index
// signature for that).
//
// Source schemas:
//   https://ucp.dev/2026-04-08/schemas/shopping/*
//   https://ucp.epromo.lt/ucp/specs/*   https://ucp.officeday.lt/ucp/specs/*

// ─────────────────────────────────────────────────────────────────────────
// Money primitives
// ─────────────────────────────────────────────────────────────────────────

/** types/amount.json — integer in ISO-4217 MINOR units, >= 0. */
export type Amount = number;

/** types/signed_amount.json — integer in minor units, may be negative. */
export type SignedAmount = number;

/** types/price.json — money WITH explicit currency (catalog/variant prices). */
export interface Price {
  amount: Amount;
  currency: string; // ^[A-Z]{3}$
}

/** types/price_range.json */
export interface PriceRange {
  min: Price;
  max: Price;
}

/** Inline unit_price object on variant.json (NB: not a standalone schema). */
export interface UnitPrice {
  amount: Amount; // precomputed (price / measure.value) * reference.value
  currency: string;
  measure: { value: number; unit: string };
  reference: { value: number; unit: string };
}

/** types/total.json — one cost-breakdown row. amount is a SIGNED bare integer. */
export interface Total {
  type: string; // subtotal | items_discount | discount | fulfillment | tax | fee | total | <vendor>.<custom>
  display_text?: string;
  amount: SignedAmount;
  /** types/totals.json sub-line itemization. */
  lines?: { display_text: string; amount: SignedAmount }[];
}

/** types/totals.json — exactly one `subtotal` and one `total`. */
export type Totals = Total[];

// ─────────────────────────────────────────────────────────────────────────
// Catalog primitives
// ─────────────────────────────────────────────────────────────────────────

export interface Media {
  type: string; // image | video | model_3d
  url: string;
  alt_text?: string;
  width?: number;
  height?: number;
}

export interface Category {
  value: string; // e.g. "Daržovės > Agurkai" or a code
  taxonomy?: string;
}

export interface Description {
  plain?: string;
  html?: string;
  markdown?: string;
}

export interface SelectedOption {
  name: string;
  id?: string;
  label: string;
}

export interface OptionValue {
  id?: string;
  label?: string;
  name?: string;
  // detail responses add availability signals (available, exists)
  available?: boolean;
  exists?: boolean;
  [k: string]: unknown;
}

export interface ProductOption {
  name: string;
  values: OptionValue[];
}

export interface Availability {
  available?: boolean;
  status?: string; // in_stock | backorder | preorder | out_of_stock | discontinued
  /** Units in stock — cap the quantity selector at this. */
  available_quantity?: number;
}

export interface Barcode {
  type: string; // UPC | EAN | ISBN | GTIN | JAN
  value: string;
}

export interface Rating {
  value?: number;
  count?: number;
  [k: string]: unknown;
}

export interface Variant {
  id: string; // GID — used as item.id in cart/checkout
  sku?: string;
  barcodes?: Barcode[];
  handle?: string;
  title: string;
  description: Description;
  url?: string;
  categories?: Category[];
  price: Price; // {amount,currency}
  list_price?: Price;
  unit_price?: UnitPrice;
  availability?: Availability;
  options?: SelectedOption[];
  media?: Media[];
  rating?: Rating;
  tags?: string[];
  metadata?: VariantMetadata & Record<string, unknown>;
  /** UCP 2026-08-25: the unit and step a piece-sold variant is ordered in. */
  quantity_unit?: { unit?: string; display_text?: string; increment?: number };
  seller?: { name?: string; links?: Link[] };
  // lookup responses add input correlation
  inputs?: { id: string; match_type: string }[];
}

export interface Product {
  id: string;
  handle?: string;
  title: string;
  description: Description;
  url?: string;
  categories?: Category[];
  price_range: PriceRange;
  list_price_range?: PriceRange;
  media?: Media[];
  options?: ProductOption[];
  variants: Variant[]; // first = featured
  rating?: Rating;
  tags?: string[];
  metadata?: ProductMetadata & Record<string, unknown>;
  // get_product (detail) response adds effective selections
  selected?: SelectedOption[];
}

// ─────────────────────────────────────────────────────────────────────────
// Common request primitives
// ─────────────────────────────────────────────────────────────────────────

export interface Context {
  address_country?: string;
  address_region?: string;
  postal_code?: string;
  intent?: string;
  language?: string;
  currency?: string;
  eligibility?: string[];
  [k: string]: unknown;
}

export interface Buyer {
  first_name?: string;
  last_name?: string;
  email?: string;
  phone_number?: string; // E.164
  [k: string]: unknown;
}

export interface PostalAddress {
  extended_address?: string;
  street_address?: string;
  address_locality?: string;
  address_region?: string;
  address_country?: string;
  postal_code?: string;
  first_name?: string;
  last_name?: string;
  phone_number?: string;
}

export interface Link {
  type: string; // privacy_policy | terms_of_service | refund_policy | shipping_policy | faq
  url: string;
  title?: string;
}

export type Message = {
  type?: "error" | "warning" | "info";
  code?: string;
  severity?: string;
  content?: string;
  path?: string;
  [k: string]: unknown;
};

export interface PaginationRequest {
  cursor?: string;
  limit?: number; // >=1, default 10
}

export interface PaginationResponse {
  has_next_page: boolean;
  cursor?: string; // present when has_next_page === true
  total_count?: number;
}

// ─────────────────────────────────────────────────────────────────────────
// Catalog search / lookup / product
// ─────────────────────────────────────────────────────────────────────────

/** types/price_filter.json — BARE integers in context.currency (no currency field). */
export interface PriceFilter {
  min?: Amount;
  max?: Amount;
}

export interface SearchFilters {
  categories?: string[]; // OR logic; match against category.value
  price?: PriceFilter;
  [k: string]: unknown;
}

export interface SearchRequest {
  query?: string;
  context?: Context;
  filters?: SearchFilters;
  pagination?: PaginationRequest;
  signals?: Record<string, unknown>;
  attribution?: Record<string, unknown>;
}

export interface SearchResponse {
  ucp: unknown;
  products: Product[];
  pagination?: PaginationResponse;
  messages?: Message[];
}

export interface LookupRequest {
  ids: string[];
  filters?: SearchFilters;
  context?: Context;
}

export interface LookupResponse {
  ucp: unknown;
  products: Product[];
  messages?: Message[];
}

export interface GetProductRequest {
  id: string; // product or variant id
  selected?: SelectedOption[];
  preferences?: string[];
  filters?: SearchFilters;
  context?: Context;
}

export interface GetProductResponse {
  ucp: unknown;
  product: Product;
  messages?: Message[];
}

// ─────────────────────────────────────────────────────────────────────────
// Cart / checkout / order line items
//   NB: item.price is an AMOUNT (bare integer, minor units) — currency comes
//   from the PARENT object's `currency`. This differs from catalog Price.
// ─────────────────────────────────────────────────────────────────────────

export interface LineItemItem {
  id: string; // variant id / SKU recognised by the merchant
  title?: string; // response only
  price?: Amount; // response only — bare integer, minor units
  image_url?: string; // response only
}

export interface LineItem {
  id?: string; // omit on create, optional on update
  item: LineItemItem;
  quantity: number; // >= 1
  totals?: Total[]; // response only
  parent_id?: string;
  /** Vendor flags, e.g. `lt.officeday.promotional_gift: true` (see vendor.ts). */
  [k: string]: unknown;
}

// ─── Discount extension (dev.ucp.shopping.discount) — Officeday ─────────────

/** discount.json `applied_discount`. amount is a POSITIVE magnitude in minor units. */
export interface AppliedDiscount {
  code?: string;
  title: string;
  amount: Amount;
  method?: string; // each | across
  automatic?: boolean;
  [k: string]: unknown;
}

export interface Discounts {
  /** Request: codes to apply (replaces previous; [] clears). Response: codes in effect. */
  codes?: string[];
  /** Response only: what the pricing engine honoured (code-based + automatic). */
  applied?: AppliedDiscount[];
}

export interface Cart {
  ucp?: unknown;
  id: string;
  line_items: LineItem[];
  context?: Context;
  buyer?: Buyer;
  signals?: Record<string, unknown>;
  attribution?: Record<string, unknown>;
  currency: string;
  totals: Totals;
  messages?: Message[];
  links?: Link[];
  /** Officeday: opens this basket in the storefront checkout (handoff). */
  continue_url?: string;
  expires_at?: string;
  discounts?: Discounts;
  /** Vendor extensions: `${ns}.order_constraints`, `${ns}.delivery_constraints`,
   *  `${ns}.line_availability`, `${ns}.context` — read via vendor.ts. */
  [k: string]: unknown;
}

export interface CreateCartRequest {
  line_items: LineItem[]; // required
  context?: Context;
  buyer?: Buyer;
  discounts?: Discounts;
}

export interface UpdateCartRequest {
  id: string;
  line_items: LineItem[]; // full replacement
  context?: Context;
  buyer?: Buyer;
  discounts?: Discounts;
}

export type CheckoutStatus =
  | "incomplete"
  | "requires_escalation"
  | "ready_for_complete"
  | "complete_in_progress"
  | "completed"
  | "canceled";

/** A payment instrument advertised on the checkout (payment.instruments[]). */
export interface PaymentInstrument {
  id: string;
  handler_id: string;
  type: string; // tokenized_card | bank_link | credit_account | ...
  billing_address?: PostalAddress;
  credential?: Record<string, unknown>;
  display?: Record<string, unknown>;
  selected?: boolean;
  [k: string]: unknown;
}

export interface Payment {
  instruments?: PaymentInstrument[];
}

// ─── Fulfillment extension (delivery methods / slots on the checkout) ───────

/** types/fulfillment_option.json — a delivery option (slot / day) within a group. */
export interface FulfillmentOption {
  id: string;
  title: string;
  description?: string;
  carrier?: string;
  earliest_fulfillment_time?: string;
  latest_fulfillment_time?: string;
  totals: Total[]; // price of this option, currency from the checkout
}

/** types/fulfillment_group.json — package of line items with options. */
export interface FulfillmentGroup {
  id: string;
  line_item_ids: string[];
  options?: FulfillmentOption[];
  selected_option_id?: string | null;
  /** `${ns}.fulfillment.b2b_constraints` — per-group B2B minimum-order data. */
  [k: string]: unknown;
}

/** types/fulfillment_method.json — shipping/pickup with destinations + groups. */
export interface FulfillmentMethod {
  id: string;
  type: "shipping" | "pickup";
  line_item_ids: string[];
  destinations?: unknown[];
  selected_destination_id?: string | null;
  groups?: FulfillmentGroup[];
}

/** types/fulfillment.json (checkout-side container). */
export interface CheckoutFulfillment {
  methods?: FulfillmentMethod[];
  available_methods?: unknown[];
}

// ─── Payment handlers advertised on the checkout (ucp.payment_handlers) ────

export interface AvailablePaymentInstrument {
  type: string; // tokenized_card | bank_link | credit_account | ...
  constraints?: Record<string, unknown>;
}

export interface PaymentHandlerRef {
  id: string; // e.g. "epromo-seb-banklink" / "officeday-credit-account" — instrument.handler_id
  version?: string;
  available_instruments?: AvailablePaymentInstrument[];
}

/** The `ucp` envelope on a checkout response (carries payment_handlers). */
export interface CheckoutUcp {
  version?: string;
  status?: string;
  payment_handlers?: Record<string, PaymentHandlerRef[]>;
  capabilities?: Record<string, unknown>;
  services?: Record<string, unknown>;
}

export interface OrderConfirmation {
  id: string; // GUID — the API handle
  label?: string;
  permalink_url: string;
  /** `${ns}.order_number` — human number (e.g. MLT01410022 / PLT00012345), display-only. */
  [k: string]: unknown;
}

export interface Checkout {
  ucp?: CheckoutUcp;
  id: string;
  line_items: LineItem[];
  buyer?: Buyer;
  context?: Context;
  signals?: Record<string, unknown>;
  attribution?: Record<string, unknown>;
  status: CheckoutStatus;
  currency: string;
  totals: Totals;
  messages?: Message[];
  links: Link[];
  expires_at?: string;
  /** Bank-link redirect (requires_escalation) or the Officeday storefront handoff. */
  continue_url?: string;
  payment?: Payment;
  /** Fulfillment extension — delivery methods, groups and options (slots / days). */
  fulfillment?: CheckoutFulfillment;
  discounts?: Discounts;
  order?: OrderConfirmation;
  /** Vendor extensions — read via vendor.ts. */
  [k: string]: unknown;
}

export interface CreateCheckoutRequest {
  line_items: LineItem[];
  buyer?: Buyer;
  context?: Context;
  payment?: Payment;
  cart_id?: string; // cart-to-checkout conversion
  discounts?: Discounts;
}

/** Instrument echoed back at /complete (per the merchant's handler schemas). */
export interface CompletePaymentInstrument {
  handler_id: string;
  type: string;
  id?: string;
  selected?: boolean;
  /** bank_link: absolute public https URL the bank returns the buyer to (UX only). */
  return_url?: string;
}

export interface CompleteCheckoutRequest {
  payment: { instruments: CompletePaymentInstrument[] };
}

// ─────────────────────────────────────────────────────────────────────────
// Order
// ─────────────────────────────────────────────────────────────────────────

export interface OrderLineItem {
  id: string;
  item: LineItemItem;
  quantity: { original?: number; total: number; fulfilled: number };
  totals: Total[];
  status: "processing" | "partial" | "fulfilled" | "removed";
  parent_id?: string;
  [k: string]: unknown;
}

export interface Expectation {
  id: string;
  line_items: { id: string; quantity: number }[];
  method_type: "shipping" | "pickup" | "digital";
  destination: PostalAddress;
  description?: string;
  fulfillable_on?: string; // "now" | ISO 8601
}

export interface FulfillmentEvent {
  id: string;
  occurred_at: string;
  type: string; // processing | shipped | in_transit | delivered | failed_attempt | ...
  line_items: { id: string; quantity: number }[];
  tracking_number?: string;
  tracking_url?: string;
  carrier?: string;
  description?: string;
}

export interface Adjustment {
  id: string;
  type: string; // refund | return | credit | price_adjustment | dispute | cancellation
  occurred_at: string;
  status: "pending" | "completed" | "failed";
  line_items?: { id: string; quantity: number }[];
  totals?: Total[];
  description?: string;
}

export interface Order {
  ucp?: unknown;
  id: string; // GUID — use for API calls
  label?: string;
  checkout_id: string;
  permalink_url: string;
  line_items: OrderLineItem[];
  fulfillment: {
    expectations?: Expectation[];
    events?: FulfillmentEvent[];
  };
  adjustments?: Adjustment[];
  currency: string;
  totals: Totals;
  messages?: Message[];
  attribution?: Record<string, unknown>;
  /** `${ns}.order_number`, `${ns}.payment` — read via vendor.ts. */
  [k: string]: unknown;
}

// ─────────────────────────────────────────────────────────────────────────
// Vendor extensions (same shapes under lt.epromo.* and lt.officeday.*)
// ─────────────────────────────────────────────────────────────────────────

// `${ns}.order_constraints` — minimum-order data on cart + checkout.
//   B2C: flat { minimum_order_amount, current_amount, amount_remaining, satisfied }.
//   B2B: { satisfied, transport_groups: [{ transport_group, ...same fields }] }.
// Amounts are price.json objects ({amount, currency}, minor units).
export interface OrderConstraints {
  minimum_order_amount?: Price;
  current_amount?: Price;
  amount_remaining?: Price;
  satisfied?: boolean;
  transport_group?: string;
  transport_groups?: OrderConstraints[];
}

// `${ns}.delivery_constraints` — free-delivery progress on cart + checkout.
export interface DeliveryConstraints {
  free_delivery_threshold?: Price;
  current_amount?: Price;
  amount_remaining?: Price;
  free?: boolean;
  transport_group?: string;
  transport_groups?: DeliveryConstraints[];
}

// `${ns}.line_availability` — per-line stock on cart + checkout, keyed by
// line-item id ("li_<id>"). Lets the platform cap each line's quantity.
export interface LineAvailability {
  in_stock?: boolean;
  available_quantity?: number;
}

// `${ns}.payment` — settlement status on GET /orders/{id} + order webhook.
export interface VendorPayment {
  status: "pending" | "settled" | "refunded" | "failed";
  settled_at?: string; // ISO, present only when settled
}

// `${ns}.context` — which identity context a cart/checkout is bound to.
export interface VendorContext {
  context_id: string;
  type: "b2c" | "b2b";
}

export type StorageClass = "regular" | "termo" | "frozen";

/** Product-level `metadata` (lt.epromo / lt.officeday.ucp.catalog.product_metadata). */
export interface ProductMetadata {
  storage_class?: StorageClass;
  origin_country?: string;
  made_on_demand?: boolean;
  school_suitable?: boolean;
  attributes?: { title: string; value: string }[];
  /** Officeday: promotions attached to the product. */
  bonus_offers?: unknown[];
  /** Officeday: e.g. "regular" | "sale" | "outlet". */
  sales_type?: string;
  /** Officeday: ERP surcharge folded into the price (media levy). */
  additional_fee?: { title?: string; amount?: number; currency?: string };
  /** Officeday: not sold to private buyers (chilled, frozen or licensed goods). */
  sold_to_companies_only?: boolean;
}

export interface VariantMetadata {
  measure_unit?: string; // "kg" | "vnt." | ...
  stock_text?: string; // "10+kg", "50+", "0"
  packaging_amount?: number;
  is_new?: boolean;
  /**
   * Smallest orderable quantity (Officeday sells some items only by the pack).
   * A smaller quantity is not refused — the merchant raises the line to this
   * number and says so with a `quantity_adjusted` message — but an agent that
   * reads it asks for the right amount in the first place.
   */
  minimum_quantity?: number;
  /** The step the product is sold in (24 for a can sold by the box); absent means 1. */
  quantity_increment?: number;
  /** Weighed goods: the real weight is charged and any whole quantity is accepted. */
  variable_weight?: boolean;
  /**
   * ePromo: ordered only through the account manager (the storefront's "Užsakyti per vadybininką"). Not available
   * here: a cart leaves it out with `${ns}.order_through_manager`, a checkout refuses it.
   */
  order_through_manager?: boolean;
}

// Identity contexts (`${ns}.ucp.identity.contexts`) — GET /ucp/identity/contexts
export interface IdentityContext {
  id: string;
  type: "b2c" | "b2b";
  label?: string;
  address?: string | null;
  is_current: boolean;
  is_consented: boolean;
}

export interface ContextsResponse {
  contexts: IdentityContext[];
}

// switch-context (`${ns}.ucp.identity.context_switch`)
export interface ContextSwitchedResponse {
  access_token: string;
  refresh_token?: string;
  token_type: "Bearer";
  expires_in: number;
  scope: string;
}

export interface ContextConsentRequiredResponse {
  redirect_to: string;
}

// ePromo account credit (lt.epromo.ucp.account.credit) — B2B only
export interface AccountCredit {
  credit_limit: Price;
  credit_balance: Price;
  credit_remaining: Price;
  credit_blocked: boolean;
  debt_cover_percent: number;
}

// {vendor}.wishlist — GET /ucp/wishlist, POST /ucp/wishlist/items, DELETE /ucp/wishlist/items/{product_id}.
// The buyer's storefront heart list of the active context: one for all private
// addresses, one per company address.
export interface WishlistItem {
  product_id: string;
  /** The catalog entry in the active context, as lookup returns it; absent when this context no longer sells it. */
  product?: Product;
}

export interface WishlistResponse {
  ucp: { version: string };
  items: WishlistItem[];
  pagination: PaginationResponse;
  /** e.g. `{vendor}.wishlist_item_unavailable` when an item has no `product`. */
  messages?: Message[];
}

// OAuth userinfo (subset we display)
export interface UserInfo {
  sub?: string;
  name?: string;
  given_name?: string;
  family_name?: string;
  email?: string;
  phone_number?: string;
  [k: string]: unknown;
}
