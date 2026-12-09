"use client";

import { useState, useTransition } from "react";
import { completeCheckoutAction } from "@/lib/actions";
import type { PaymentOption } from "@/lib/ucp/payment";
import { HandoffCta } from "./HandoffCta";

export function PaymentOptions({
  checkoutId,
  options,
  canComplete,
  handoffUrl,
  storefrontName,
}: {
  checkoutId: string;
  options: PaymentOption[];
  canComplete: boolean;
  /** Officeday: the storefront handoff, offered as an alternative to paying here. */
  handoffUrl?: string;
  storefrontName?: string;
}) {
  const [selected, setSelected] = useState<string>(options[0]?.key ?? "");
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  if (options.length === 0) {
    return (
      <div className="space-y-3">
        <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
          Pardavėjas šiam užsakymui nesiūlo apmokėjimo per UCP.
          {!handoffUrl && " Pirmiausia pasirinkite pristatymo būdą — tada bus pateikti galimi apmokėjimo būdai."}
        </p>
        {handoffUrl && storefrontName && (
          <HandoffCta url={handoffUrl} storefrontName={storefrontName} primary />
        )}
      </div>
    );
  }

  function pay() {
    const opt = options.find((o) => o.key === selected);
    if (!opt) return;
    setError(null);
    startTransition(async () => {
      const res = await completeCheckoutAction(checkoutId, {
        handler_id: opt.handler_id,
        type: opt.type,
        id: opt.instrumentId,
      });
      // Success paths (completed / requires_escalation→bank redirect) redirect
      // server-side; reaching here means an error/other status to surface.
      if (res?.messages?.length) {
        setError(res.messages.map((m) => m.content).filter(Boolean).join(" "));
      } else if (res?.status && res.status !== "completed") {
        setError(`Užsakymo būsena: ${res.status}`);
      }
    });
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2">
        {options.map((o) => {
          const active = o.key === selected;
          return (
            <button
              key={o.key}
              type="button"
              onClick={() => setSelected(o.key)}
              className={`flex w-full items-center gap-3 rounded-xl px-4 py-3.5 text-left transition ${
                active
                  ? "bg-gray-900 text-white"
                  : "bg-white text-gray-800 ring-1 ring-gray-200 hover:ring-brand-300"
              }`}
            >
              <span
                className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${
                  active ? "border-white" : "border-gray-300"
                }`}
              >
                {active && <span className="h-2 w-2 rounded-full bg-white" />}
              </span>
              <span className="flex-1">
                <span className="block text-sm font-semibold">{o.label}</span>
                {o.hint && (
                  <span className={`block text-xs ${active ? "text-gray-300" : "text-gray-500"}`}>
                    {o.hint}
                  </span>
                )}
              </span>
              <span className="text-xl" aria-hidden>{o.icon}</span>
            </button>
          );
        })}
      </div>

      {!canComplete && (
        <p className="text-xs text-gray-500">
          Užbaikite pristatymo ir kontaktų duomenis, kad galėtumėte patvirtinti.
        </p>
      )}

      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <button
        type="button"
        onClick={pay}
        disabled={pending || !selected || !canComplete}
        className="w-full rounded-lg bg-accent-500 px-4 py-3 font-semibold text-white hover:bg-accent-600 disabled:opacity-50"
      >
        {pending ? "Apmokama…" : "Patvirtinti užsakymą"}
      </button>

      {handoffUrl && storefrontName && (
        <p className="text-center text-xs text-gray-400">
          arba{" "}
          <a href={handoffUrl} className="text-brand-600 underline">
            užbaikite šį krepšelį {storefrontName} svetainėje
          </a>
        </p>
      )}
    </div>
  );
}
