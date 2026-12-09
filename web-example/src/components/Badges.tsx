import { storageBadge } from "@/lib/ucp/display";
import type { Product, Variant } from "@/lib/ucp/types";
import { productMeta, variantMeta } from "@/lib/ucp/display";
import { discountPercent } from "@/lib/ucp/money";

export function ProductBadges({ product }: { product: Product }) {
  const meta = productMeta(product);
  const variant = product.variants[0];
  const vMeta = variant ? variantMeta(variant) : {};
  const storage = storageBadge(meta.storage_class);
  const pct =
    variant?.list_price && variant.price
      ? discountPercent(variant.price, variant.list_price)
      : 0;

  return (
    <div className="flex flex-wrap gap-1">
      {pct > 0 && (
        <span className="rounded bg-accent-500 px-1.5 py-0.5 text-xs font-bold text-white">
          -{pct}%
        </span>
      )}
      {vMeta.is_new && (
        <span className="rounded bg-brand-600 px-1.5 py-0.5 text-xs font-semibold text-white">
          Naujiena
        </span>
      )}
      {storage && (
        <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${storage.className}`}>
          {storage.label}
        </span>
      )}
      {meta.school_suitable && (
        <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-emerald-700">
          Mokykloms
        </span>
      )}
    </div>
  );
}

export function StockBadge({ variant }: { variant: Variant }) {
  const vMeta = variantMeta(variant);
  const available = variant.availability?.available !== false;
  const qty = variant.availability?.available_quantity;
  // Prefer ePromo's stock text — it is exactly what the storefront shows ("50+",
  // "10+kg", "18"), so a capped quantity renders as "50+" and not a misleading
  // "50 vnt.". A bare number gets the variant's measure unit appended; the
  // structured quantity is the fallback.
  const unit = vMeta.measure_unit || "vnt.";
  const text = vMeta.stock_text;
  const stock = text
    ? /^\d+([.,]\d+)?$/.test(text)
      ? `${text} ${unit}`
      : text
    : typeof qty === "number"
      ? `${qty} ${unit}`
      : undefined;
  if (stock) {
    return (
      <span className={available ? "text-brand-600" : "text-gray-400"}>
        Likutis: {stock}
      </span>
    );
  }
  return (
    <span className={available ? "text-brand-600" : "text-red-500"}>
      {available ? "Yra sandėlyje" : "Nėra sandėlyje"}
    </span>
  );
}
