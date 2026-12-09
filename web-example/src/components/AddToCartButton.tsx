"use client";

import { useState, useTransition } from "react";
import { QtyStepper } from "./QtyStepper";
import { addToCartAction } from "@/lib/actions";
import { NO_RULE, firstBuyable, formatQuantity, type QuantityRule } from "@/lib/ucp/quantity";

export function AddToCartButton({
  variantId,
  disabled = false,
  layout = "row",
  rule = NO_RULE,
  companiesOnly = false,
  managerOnly = false,
}: {
  variantId: string;
  disabled?: boolean;
  layout?: "row" | "stacked";
  /** Minimum and step from the catalog (`metadata.minimum_quantity`, `quantity_unit.increment`). */
  rule?: QuantityRule;
  /** Officeday: not sold to private buyers (`metadata.sold_to_companies_only`). */
  companiesOnly?: boolean;
  /** ePromo: ordered only through the account manager (`metadata.order_through_manager`). */
  managerOnly?: boolean;
}) {
  // Start at the first quantity the merchant sells, not at 1: it would raise the
  // line anyway (and say so), so asking for 1 only tells the buyer the wrong price.
  const floor = firstBuyable(rule);
  const [qty, setQty] = useState(floor);
  const [pending, startTransition] = useTransition();
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The merchant may hold a different quantity than we asked for (stock). It
  // tells us so; passing that on is the storefront's half of the deal. The
  // published stock is no cap: like the storefront's "50+" it stops at a
  // disclosure ceiling, so the merchant clamps to the real stock and says so.
  const [notice, setNotice] = useState<string | null>(null);

  if (managerOnly) {
    // As on epromo.lt: listed, but ordered only through the account manager — no add button.
    return (
      <p className="rounded-md border border-gray-300 px-3 py-2 text-center text-sm font-medium text-gray-700">
        Užsakyti per vadybininką
      </p>
    );
  }

  if (companiesOnly) {
    // As on officeday.lt: listed, but a private buyer cannot put it in the basket.
    return (
      <p className="rounded-md bg-gray-50 px-3 py-2 text-sm text-gray-600">
        Tik verslo klientams
      </p>
    );
  }

  function add() {
    // NON-optimistic by design: the button shows "Dedama…" while the server
    // action runs and flips to "Įdėta ✓" only after the backend CONFIRMED the
    // add. The header badge is not bumped ahead of time either — the real count
    // flows in via the layout revalidation the successful action triggers. The
    // earlier optimistic version showed a tick (and a bumped badge) even when
    // the backend silently dropped the add, misleading both buyers and the e2e
    // suite, which treats the badge as the authoritative success signal.
    setError(null);
    setNotice(null);
    startTransition(async () => {
      const res = await addToCartAction(variantId, qty, rule.unit);
      if (res.ok) {
        setDone(true);
        setNotice(res.notice ?? null);
        setTimeout(() => setDone(false), 1500);
      } else {
        setError(res.message ?? "Nepavyko įdėti");
      }
    });
  }

  return (
    <div className="flex flex-col gap-1">
      <div className={layout === "row" ? "flex items-center gap-2" : "flex flex-col gap-2"}>
        <QtyStepper
          value={qty}
          onChange={setQty}
          disabled={disabled || pending}
          min={floor}
          step={rule.step}
          size="sm"
        />
        <button
          type="button"
          onClick={add}
          disabled={disabled || pending}
          className="flex-1 rounded-md bg-brand-600 px-3 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
        >
          {disabled ? "Nėra" : done ? "Įdėta ✓" : pending ? "Dedama…" : "Į krepšelį"}
        </button>
      </div>
      <QuantityHint rule={rule} />
      {notice && <p className="text-xs text-amber-700">{notice}</p>}
      {error && <p className="text-xs text-red-500">{error}</p>}
    </div>
  );
}

/** "Parduodama po N vnt." (the first buyable quantity) and, when it differs, the step. */
export function QuantityHint({ rule }: { rule: QuantityRule }) {
  const floor = firstBuyable(rule);
  if (rule.pack) return <p className="text-xs text-gray-400">Pakuotė {formatQuantity(rule.pack)} {rule.unit}</p>;
  if (rule.unit) return floor > 1 ? <p className="text-xs text-gray-400">Parduodama nuo {floor} {rule.unit}</p> : null;
  return (
    <>
      {floor > 1 && <p className="text-xs text-gray-400">Parduodama po {floor} vnt.</p>}
      {rule.step > 1 && rule.step !== floor && (
        <p className="text-xs text-gray-400">Kiekis keičiamas po {rule.step} vnt.</p>
      )}
    </>
  );
}
