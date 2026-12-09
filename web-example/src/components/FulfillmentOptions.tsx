"use client";

import { useState, useTransition } from "react";
import { selectFulfillmentAction } from "@/lib/actions";
import { formatAmount } from "@/lib/ucp/money";
import type { CheckoutFulfillment, FulfillmentOption, Total } from "@/lib/ucp/types";

function optionPrice(totals: Total[]): number {
  const total = totals.find((t) => t.type === "total");
  if (total) return total.amount;
  return totals.reduce((s, t) => s + t.amount, 0);
}

// Date key (grouping) + time label (slot pill). ePromo puts the date in `title`
// ("2026-07-02") and the window in earliest/latest_fulfillment_time; some
// contexts put the time directly in the title ("2026-06-29 10:00–12:00").
function parseOption(o: FulfillmentOption): { dateKey: string; timeLabel: string } {
  const time = (s?: string) =>
    s ? new Date(s).toLocaleTimeString("lt-LT", { hour: "2-digit", minute: "2-digit" }) : "";

  const titleMatch = o.title?.match(/^(\d{4}-\d{2}-\d{2})(?:[ T]+(.+))?$/);
  const dateKey = o.earliest_fulfillment_time?.slice(0, 10) ?? titleMatch?.[1] ?? "—";

  let timeLabel: string;
  if (o.earliest_fulfillment_time) {
    const a = time(o.earliest_fulfillment_time);
    const b = o.latest_fulfillment_time ? time(o.latest_fulfillment_time) : "";
    timeLabel = b && b !== a ? `${a}–${b}` : a || "Visą dieną";
  } else if (titleMatch?.[2]) {
    timeLabel = titleMatch[2];
  } else if (o.title && !titleMatch) {
    timeLabel = o.title;
  } else {
    timeLabel = "Visą dieną";
  }
  return { dateKey, timeLabel };
}

const WEEKDAYS = ["Sk", "Pr", "An", "Tr", "Kt", "Pn", "Št"];

function weekday(dateKey: string): string {
  if (dateKey === "—") return "";
  const d = new Date(`${dateKey}T12:00:00`);
  return Number.isNaN(d.getTime()) ? "" : WEEKDAYS[d.getDay()];
}

function dayNumber(dateKey: string): string {
  if (dateKey === "—") return "•";
  const d = new Date(`${dateKey}T12:00:00`);
  return Number.isNaN(d.getTime()) ? dateKey : String(d.getDate());
}

interface DateBucket {
  dateKey: string;
  options: { option: FulfillmentOption; timeLabel: string }[];
}

function groupByDate(options: FulfillmentOption[]): DateBucket[] {
  const map = new Map<string, DateBucket>();
  for (const option of options) {
    const { dateKey, timeLabel } = parseOption(option);
    const bucket = map.get(dateKey) ?? { dateKey, options: [] };
    bucket.options.push({ option, timeLabel });
    map.set(dateKey, bucket);
  }
  return Array.from(map.values()).sort((a, b) => (a.dateKey < b.dateKey ? -1 : 1));
}

export function FulfillmentOptions({
  checkoutId,
  fulfillment,
  currency,
}: {
  checkoutId: string;
  fulfillment?: CheckoutFulfillment;
  currency: string;
}) {
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [activeDate, setActiveDate] = useState<Record<string, string>>({});

  const methods = fulfillment?.methods ?? [];
  const groups = methods.flatMap((m) =>
    (m.groups ?? []).map((g) => ({ method: m, group: g })),
  );

  if (groups.length === 0) {
    return (
      <p className="text-sm text-gray-500">
        Pristatymo būdai bus pateikti pasirinkus kontekstą / adresą.
      </p>
    );
  }

  function choose(groupId: string, optionId: string) {
    setError(null);
    startTransition(async () => {
      const res = await selectFulfillmentAction(checkoutId, groupId, optionId);
      if (!res.ok) setError(res.message ?? "Nepavyko pasirinkti pristatymo");
    });
  }

  return (
    <div className={`space-y-5 ${pending ? "opacity-60" : ""}`}>
      {/* One checkout is one order. A business splits it into several groups
          (packages) only for a platform that declares supports_multi_group,
          which this store does not — ePromo and Officeday send one group. */}
      {groups.length > 1 && (
        <p className="rounded-lg bg-sky-50 p-2 text-xs text-sky-800">
          Užsakymas bus pristatytas {groups.length} siuntomis — pasirinkite laiką
          kiekvienai.
        </p>
      )}

      {groups.map(({ method, group }, i) => {
        const buckets = groupByDate(group.options ?? []);
        const selectedBucket = buckets.find((b) =>
          b.options.some((o) => o.option.id === group.selected_option_id),
        );
        const active =
          activeDate[group.id] ?? selectedBucket?.dateKey ?? buckets[0]?.dateKey;
        const activeBucket = buckets.find((b) => b.dateKey === active) ?? buckets[0];

        // No day can take the whole cart (baskets the merchant keeps apart):
        // the checkout's error message says which lines to remove.
        if (buckets.length === 0) {
          return (
            <div key={group.id} className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">
              Šio krepšelio negalima pristatyti vienu pristatymu, todėl pristatymo
              datos pasirinkti negalima. Pašalinkite dalį prekių pagal pranešimą
              viršuje ir užsakykite jas atskirai.
            </div>
          );
        }

        return (
          <div key={group.id} className="rounded-xl bg-gray-50 p-4">
            {groups.length > 1 && (
              <p className="mb-3 text-xs font-medium text-gray-600">
                {method.type === "pickup" ? "Atsiėmimas" : "Pristatymas"} {i + 1} ·{" "}
                {group.line_item_ids.length} prekė(s)
              </p>
            )}

            {/* Date circles */}
            <p className="mb-2 text-sm font-medium text-gray-700">
              Pasirinkite pristatymo datą:
            </p>
            <div className="flex gap-3 overflow-x-auto pb-1">
              {buckets.map((b) => {
                const isActive = b.dateKey === active;
                const hasSelected = b.options.some(
                  (o) => o.option.id === group.selected_option_id,
                );
                return (
                  <button
                    key={b.dateKey}
                    type="button"
                    onClick={() =>
                      setActiveDate((prev) => ({ ...prev, [group.id]: b.dateKey }))
                    }
                    className="flex shrink-0 flex-col items-center gap-1"
                  >
                    <span className="text-[11px] uppercase text-gray-400">
                      {weekday(b.dateKey)}
                    </span>
                    <span
                      className={`relative flex h-12 w-12 items-center justify-center rounded-full text-base font-semibold transition ${
                        isActive
                          ? "bg-gray-900 text-white"
                          : "bg-white text-gray-700 hover:bg-gray-100"
                      }`}
                    >
                      {dayNumber(b.dateKey)}
                      {hasSelected && !isActive && (
                        <span className="absolute -bottom-0.5 h-1.5 w-1.5 rounded-full bg-brand-500" />
                      )}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Time pills for the active date */}
            <p className="mb-2 mt-4 text-sm font-medium text-gray-700">
              Pasirinkite pristatymo laiką:
            </p>
            <div className="flex flex-wrap gap-2">
              {(activeBucket?.options ?? []).map(({ option, timeLabel }) => {
                const isSelected = option.id === group.selected_option_id;
                const price = optionPrice(option.totals);
                return (
                  <button
                    key={option.id}
                    type="button"
                    disabled={pending}
                    onClick={() => choose(group.id, option.id)}
                    className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                      isSelected
                        ? "bg-gray-900 text-white"
                        : "bg-white text-gray-800 ring-1 ring-gray-200 hover:ring-brand-300"
                    }`}
                  >
                    {timeLabel}
                    {price > 0 && (
                      <span className={isSelected ? "text-gray-300" : "text-gray-400"}>
                        {" "}· {formatAmount(price, currency)}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}

      {error && <p className="text-sm text-red-500">{error}</p>}
    </div>
  );
}
