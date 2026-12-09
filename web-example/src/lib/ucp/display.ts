// Presentation helpers over UCP product/variant data + vendor metadata.

import type { StoreKey } from "@/lib/stores";
import { storeHref } from "@/lib/stores";
import type {
  ProductMetadata,
  VariantMetadata,
  Product,
  StorageClass,
  Variant,
} from "./types";

export function featuredVariant(product: Product): Variant {
  return product.variants[0];
}

export function featuredImage(product: Product): string | undefined {
  const fromProduct = product.media?.find((m) => m.type === "image")?.url;
  if (fromProduct) return fromProduct;
  return featuredVariant(product)?.media?.find((m) => m.type === "image")?.url;
}

export function productMeta(product: Product): ProductMetadata {
  return (product.metadata ?? {}) as ProductMetadata;
}

export function variantMeta(variant: Variant): VariantMetadata {
  return (variant.metadata ?? {}) as VariantMetadata;
}

export function productHref(store: StoreKey, product: Product): string {
  return storeHref(store, `/product/${encodeURIComponent(product.id)}`);
}

export interface StorageBadge {
  label: string;
  className: string;
}

export function storageBadge(cls?: StorageClass): StorageBadge | null {
  switch (cls) {
    case "frozen":
      return { label: "❄ Šaldyta", className: "bg-sky-100 text-sky-700" };
    case "termo":
      return { label: "🌡 Šaldoma", className: "bg-cyan-100 text-cyan-700" };
    default:
      return null;
  }
}

export function isAvailable(variant: Variant): boolean {
  // Default to available unless explicitly false.
  return variant.availability?.available !== false;
}

export function availabilityLabel(variant: Variant): string {
  const status = variant.availability?.status;
  switch (status) {
    case "out_of_stock":
      return "Nėra sandėlyje";
    case "discontinued":
      return "Nebeprekiaujama";
    case "backorder":
      return "Pagal užsakymą";
    case "preorder":
      return "Išankstinis užsakymas";
    case "in_stock":
      return "Yra sandėlyje";
    default:
      return isAvailable(variant) ? "Yra sandėlyje" : "Nėra sandėlyje";
  }
}

export function plainDescription(product: Product): string {
  const d = product.description;
  if (d?.plain) return d.plain;
  if (d?.markdown) return d.markdown;
  return "";
}
