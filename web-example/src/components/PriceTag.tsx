import { formatPrice, formatUnitPrice } from "@/lib/ucp/money";
import type { Variant } from "@/lib/ucp/types";

export function PriceTag({
  variant,
  size = "md",
}: {
  variant: Variant;
  size?: "md" | "lg";
}) {
  const hasDiscount =
    variant.list_price &&
    variant.list_price.currency === variant.price.currency &&
    variant.list_price.amount > variant.price.amount;

  // `unit_price` exists for shelf comparison ("€/kg"), so it earns its line only
  // when it says something the price does not. For a product sold by the piece
  // the merchant quotes the same number per 1 vnt., and printing "3,07 € ·
  // 3,07 €/vnt." twice is noise the merchant's own shelf does not carry.
  const u = variant.unit_price;
  const unitPriceIsRedundant =
    !!u &&
    u.currency === variant.price.currency &&
    u.amount === variant.price.amount &&
    u.measure?.value === u.reference?.value &&
    u.measure?.unit === u.reference?.unit;

  return (
    <div className="flex flex-col">
      <div className="flex items-baseline gap-2">
        <span
          className={`font-bold ${size === "lg" ? "text-2xl" : "text-lg"} ${
            hasDiscount ? "text-accent-600" : "text-brand-800"
          }`}
        >
          {formatPrice(variant.price)}
        </span>
        {hasDiscount && variant.list_price && (
          <span className="text-sm text-gray-400 line-through">
            {formatPrice(variant.list_price)}
          </span>
        )}
      </div>
      {u && !unitPriceIsRedundant && (
        <span className="text-xs text-gray-500">{formatUnitPrice(u)}</span>
      )}
    </div>
  );
}
