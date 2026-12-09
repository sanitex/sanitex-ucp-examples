"use client";

import { useState, useTransition } from "react";
import { applyCartDiscountAction, applyCheckoutDiscountAction } from "@/lib/actions";
import { formatAmount } from "@/lib/ucp/money";
import { discountCodeMessageText, isDiscountCodeMessage } from "@/lib/ucp/messages";
import type { Discounts, Message } from "@/lib/ucp/types";

// dev.ucp.shopping.discount (Officeday): codes go in `discounts.codes`, what the
// pricing engine honoured comes back in `discounts.applied` and as a negative
// `discount` total. A rejected code is a messages[] entry on a still-valid
// basket — shown inline here, never as a page-level error.
export function DiscountCodeForm({
  target,
  discounts,
  currency,
  messages,
}: {
  target: { kind: "cart" } | { kind: "checkout"; id: string };
  discounts?: Discounts;
  currency: string;
  messages?: Message[];
}) {
  const [code, setCode] = useState("");
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const activeCodes = discounts?.codes ?? [];
  const applied = (discounts?.applied ?? []).filter((a) => a.amount > 0 || a.automatic);
  const rejected = (messages ?? []).find(isDiscountCodeMessage);

  function run(next: string) {
    setError(null);
    startTransition(async () => {
      const res =
        target.kind === "cart"
          ? await applyCartDiscountAction(next)
          : await applyCheckoutDiscountAction(target.id, next);
      if (!res.ok) setError(res.message ?? "Nepavyko pritaikyti kodo.");
      else setCode("");
    });
  }

  return (
    <div className="rounded-lg bg-gray-50 p-3">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
        Nuolaidos kodas
      </p>

      {activeCodes.length > 0 ? (
        <div className="flex items-center justify-between gap-2 text-sm">
          <span className="rounded-md bg-white px-2 py-1 font-mono text-brand-700 ring-1 ring-brand-200">
            {activeCodes.join(", ")}
          </span>
          <button
            type="button"
            disabled={pending}
            onClick={() => run("")}
            className="text-xs text-gray-400 hover:text-red-500 disabled:opacity-50"
          >
            Pašalinti
          </button>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (code.trim()) run(code);
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="pvz. WELCOME10"
            aria-label="Nuolaidos kodas"
            disabled={pending}
            className="min-w-0 flex-1 rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm uppercase outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-200"
          />
          <button
            type="submit"
            disabled={pending || !code.trim()}
            className="rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            {pending ? "…" : "Taikyti"}
          </button>
        </form>
      )}

      {applied.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs text-gray-600">
          {applied.map((a, i) => (
            <li key={`${a.code ?? a.title}-${i}`} className="flex justify-between gap-2">
              <span>{a.automatic ? "🎁 " : "🏷️ "}{a.title}</span>
              {a.amount > 0 && (
                <span className="text-accent-600">−{formatAmount(a.amount, currency)}</span>
              )}
            </li>
          ))}
        </ul>
      )}

      {(error || (rejected && activeCodes.length > 0)) && (
        <p className="mt-2 text-xs text-red-600">
          {error ?? (rejected ? discountCodeMessageText(rejected) : null)}
        </p>
      )}
    </div>
  );
}
