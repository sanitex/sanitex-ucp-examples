import type { Totals } from "@/lib/ucp/types";
import { formatAmount, totalLabel } from "@/lib/ucp/money";

// Renders a UCP totals[] array IN ORDER, exactly as the business provides it.
// Currency is carried on the parent object and passed in. Discounts are already
// negative; we render them as-is.
export function TotalsTable({
  totals,
  currency,
  hideTypes,
  footnote,
}: {
  totals: Totals;
  currency: string;
  // Total types this checkout must not state. A guest handing over to the merchant
  // has its delivery priced there — and a grand total that quietly contains that
  // unshown fee is worse than no grand total at all.
  hideTypes?: string[];
  // What to say instead of the totals that were withheld.
  footnote?: string;
}) {
  const shown = hideTypes?.length ? totals.filter((t) => !hideTypes.includes(t.type)) : totals;
  return (
    <dl className="space-y-1.5 text-sm">
      {shown.map((t, i) => {
        const isTotal = t.type === "total";
        const isDiscount = t.type === "discount" || t.type === "items_discount";
        return (
          <div
            key={`${t.type}-${i}`}
            className={`flex items-baseline justify-between ${
              isTotal ? "mt-2 border-t border-gray-200 pt-2 text-base font-bold text-brand-800" : ""
            }`}
          >
            <dt className={isDiscount ? "text-accent-600" : "text-gray-600"}>
              {totalLabel(t)}
            </dt>
            <dd className={isDiscount ? "text-accent-600" : isTotal ? "" : "text-gray-800"}>
              {formatAmount(t.amount, currency)}
            </dd>
          </div>
        );
      })}
      {footnote && (
        <div className="mt-2 border-t border-gray-200 pt-2 text-xs text-gray-600">{footnote}</div>
      )}
    </dl>
  );
}
