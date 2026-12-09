import { formatPrice } from "@/lib/ucp/money";
import type { Price } from "@/lib/ucp/types";

// ePromo-web-style progress nudge: icon + "X € liko iki …" + green bar,
// built from structured price numbers.
export function ProgressNudge({
  icon,
  current,
  target,
  remaining,
  text,
}: {
  icon: string;
  current?: Price;
  target?: Price;
  remaining?: Price;
  text: string;
}) {
  const cur = current?.amount ?? 0;
  const tgt = target?.amount ?? 0;
  const pct = tgt > 0 ? Math.min(100, Math.round((cur / tgt) * 100)) : 0;
  const rem = remaining ? formatPrice(remaining) : null;

  return (
    <div className="rounded-lg bg-gray-50 p-3">
      <div className="flex items-center gap-2 text-sm text-gray-700">
        <span aria-hidden>{icon}</span>
        <span>
          {rem ? (
            <>
              <span className="font-semibold text-gray-900">{rem}</span> {text}
            </>
          ) : (
            text
          )}
        </span>
      </div>
      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-gray-200">
        <div
          className="h-full rounded-full bg-brand-500 transition-all"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
