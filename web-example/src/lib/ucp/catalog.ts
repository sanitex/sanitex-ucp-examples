// Catalog operations (search / lookup / product detail). All are reads, so they
// use ucpRead (RSC-safe, redirects to refresh on token expiry).

import { ucpRead } from "./server";
import { DEFAULT_CONTEXT } from "./env";
import { hasRule, quantityRule, type QuantityRule } from "./quantity";
import type {
  GetProductRequest,
  GetProductResponse,
  LookupResponse,
  SearchFilters,
  SearchRequest,
  SearchResponse,
  PaginationRequest,
  SelectedOption,
} from "./types";

export interface SearchParams {
  query?: string;
  filters?: SearchFilters;
  pagination?: PaginationRequest;
}

export async function searchCatalog(params: SearchParams): Promise<SearchResponse> {
  const body: SearchRequest = {
    context: { ...DEFAULT_CONTEXT },
  };
  if (params.query) body.query = params.query;
  if (params.filters && Object.keys(params.filters).length) body.filters = params.filters;
  if (params.pagination) body.pagination = params.pagination;
  return ucpRead<SearchResponse>("/catalog/search", { method: "POST", body });
}

export async function getProduct(
  id: string,
  opts?: { selected?: SelectedOption[]; preferences?: string[] },
): Promise<GetProductResponse> {
  const body: GetProductRequest = {
    id,
    context: { ...DEFAULT_CONTEXT },
  };
  if (opts?.selected?.length) body.selected = opts.selected;
  if (opts?.preferences?.length) body.preferences = opts.preferences;
  return ucpRead<GetProductResponse>("/catalog/product", { method: "POST", body });
}

export async function lookupCatalog(ids: string[]): Promise<LookupResponse> {
  return ucpRead<LookupResponse>("/catalog/lookup", {
    method: "POST",
    body: { ids, context: { ...DEFAULT_CONTEXT } },
  });
}

/**
 * The quantity rule (minimum and step) per line id.
 *
 * A cart line carries no such rule — the merchant enforces it on write — but a
 * storefront that lets the buyer ask for less is not showing them the shop they
 * are actually in: Officeday's own site adds and steps a box product by the box.
 * So the cart resolves the rule from the catalog, the same way it resolves the
 * missing images, and the quantity stepper moves the way the shop does. Absent
 * rules are simply not in the map (unit-sold products).
 */
export async function quantityRulesForIds(ids: string[]): Promise<Record<string, QuantityRule>> {
  const unique = Array.from(new Set(ids.filter(Boolean)));
  if (unique.length === 0) return {};
  const res = await lookupCatalog(unique).catch(() => null);
  if (!res) return {};

  const map: Record<string, QuantityRule> = {};
  for (const product of res.products ?? []) {
    for (const variant of product.variants ?? []) {
      const rule = quantityRule(variant);
      if (!hasRule(rule)) continue;
      map[variant.id] = rule;
      for (const input of variant.inputs ?? []) map[input.id] = rule;
    }
  }
  return map;
}

/**
 * ePromo cart/checkout line items don't carry images, so resolve them from the
 * catalog. Returns a map keyed by variant id, product id, and any request id
 * that matched — so a line item's id resolves regardless of which it is.
 */
export async function imageMapForIds(ids: string[]): Promise<Record<string, string>> {
  const unique = Array.from(new Set(ids.filter(Boolean)));
  if (unique.length === 0) return {};
  const res = await lookupCatalog(unique).catch(() => null);
  if (!res) return {};

  const map: Record<string, string> = {};
  for (const product of res.products ?? []) {
    const productImg = product.media?.find((m) => m.type === "image")?.url;
    if (productImg) map[product.id] = productImg;
    for (const variant of product.variants ?? []) {
      const img = variant.media?.find((m) => m.type === "image")?.url ?? productImg;
      if (!img) continue;
      map[variant.id] = img;
      for (const input of variant.inputs ?? []) map[input.id] = img;
    }
  }
  return map;
}
