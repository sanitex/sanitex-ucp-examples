"use client";

import { useState, useTransition } from "react";
import { QtyStepper } from "./QtyStepper";
import { QuantityHint } from "./AddToCartButton";
import { NO_RULE, firstBuyable, formatQuantity, type QuantityRule } from "@/lib/ucp/quantity";
import { removeFromCartAction, setQuantityAction } from "@/lib/actions";
import { formatAmount } from "@/lib/ucp/money";
import type { LineItem } from "@/lib/ucp/types";

export function CartLineRow({
  line,
  currency,
  imageUrl,
  rule = NO_RULE,
  gift = false,
  amount,
}: {
  line: LineItem;
  currency: string;
  imageUrl?: string;
  /** Minimum and step from the catalog — the stepper moves the way the merchant's shop does. */
  rule?: QuantityRule;
  /** Officeday: a promotional gift — granted, not ordered; quantity is fixed. */
  gift?: boolean;
  /** The real amount behind the whole quantity (`{ns}.amount`): 10.08 kg shown as 10. */
  amount?: number;
}) {
  const [pending, startTransition] = useTransition();
  // A quantity the merchant revised (pack minimum, stock) is reported once, on
  // the write: the next read of the cart is already clean, so this is the only
  // moment the buyer can be told why the line does not say what they typed.
  const [notice, setNotice] = useState<string | null>(null);
  const variantId = line.item.id;
  const img = line.item.image_url ?? imageUrl;
  // The first buyable quantity is the floor the stepper stops at, exactly as on the
  // merchant's own storefront; below it the only honest control is "Pašalinti".
  const floor = firstBuyable(rule);
  // No stock cap: the published figure stops at a disclosure ceiling ("50+"), so
  // the merchant clamps to the real stock on the write and says so.

  // Prefer the server-computed line total; fall back to unit price × quantity.
  const lineTotal =
    line.totals?.find((t) => t.type === "total")?.amount ??
    (line.item.price ?? 0) * line.quantity;

  function changeQty(next: number) {
    setNotice(null);
    startTransition(async () => {
      const res = await setQuantityAction(variantId, next, rule.unit);
      setNotice(res.ok ? (res.notice ?? null) : (res.message ?? null));
    });
  }

  function remove() {
    startTransition(async () => {
      await removeFromCartAction(variantId);
    });
  }

  return (
    <div className={`flex gap-3 py-4 ${pending ? "opacity-60" : ""}`}>
      <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-gray-50">
        {img ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={img}
            alt={line.item.title ?? ""}
            className="h-full w-full object-contain"
          />
        ) : (
          <span className="text-2xl text-gray-300" aria-hidden>{gift ? "🎁" : "🛍️"}</span>
        )}
      </div>

      <div className="flex flex-1 flex-col">
        <p className="text-sm font-medium text-gray-800">
          {line.item.title ?? variantId}
          {gift && (
            <span className="ml-2 rounded bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-brand-700">
              Dovana
            </span>
          )}
        </p>
        {line.item.price != null && !gift && (
          <p className="text-xs text-gray-500">
            {formatAmount(line.item.price, currency)} / {rule.unit ?? "vnt."}
          </p>
        )}
        {gift ? (
          <p className="mt-auto pt-2 text-xs text-gray-500">
            {line.quantity} vnt. · pridėta pagal akciją
          </p>
        ) : (
          <div className="mt-auto flex items-center gap-3 pt-2">
            <QtyStepper
              value={line.quantity}
              onChange={changeQty}
              disabled={pending}
              min={floor}
              step={rule.step}
              size="sm"
            />
            <button
              type="button"
              onClick={remove}
              disabled={pending}
              className="text-xs text-gray-400 hover:text-red-500"
            >
              Pašalinti
            </button>
          </div>
        )}
        {!gift && amount != null && (
          <p className="pt-1 text-xs text-gray-600">
            Tikras kiekis: {formatQuantity(amount)} {rule.unit ?? ""} — mokama už jį
          </p>
        )}
        {!gift && (
          <div className="pt-1">
            <QuantityHint rule={rule} />
          </div>
        )}
        {notice && <p className="pt-1 text-xs text-amber-700">{notice}</p>}
      </div>

      <div className="shrink-0 self-center text-right font-semibold text-brand-800">
        {gift ? "0,00 €" : formatAmount(lineTotal, currency)}
      </div>
    </div>
  );
}
