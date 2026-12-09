"use client";

import { useEffect, useState } from "react";
import { resolveQuantity } from "@/lib/ucp/quantity";

/**
 * A quantity field that behaves like the merchant's own storefront: "−" / "+"
 * move by the step, and a typed number is committed once — on Enter or when the
 * field is left — after it is resolved to the minimum and the nearest step.
 * Committing per keystroke sent the half-typed "4" of "49" to the merchant.
 */
export function QtyStepper({
  value,
  onChange,
  min = 1,
  step = 1,
  max = 9999,
  disabled = false,
  size = "md",
}: {
  value: number;
  onChange: (next: number) => void;
  min?: number;
  step?: number;
  max?: number;
  disabled?: boolean;
  size?: "sm" | "md";
}) {
  const [draft, setDraft] = useState(String(value));
  const [editing, setEditing] = useState(false);
  // While a write is in flight (disabled) keep the number just committed rather than
  // flashing the old one; resync once the merchant's answer arrives.
  useEffect(() => {
    if (!editing && !disabled) setDraft(String(value));
  }, [value, editing, disabled]);

  const rule = { min, step };
  const commit = (n: number) => {
    const next = resolveQuantity(n, rule, max);
    setDraft(String(next));
    if (next !== value) onChange(next);
  };

  const btn = size === "sm" ? "h-7 w-7 text-sm" : "h-9 w-9 text-base";
  const box = size === "sm" ? "w-10 text-sm" : "w-12 text-base";

  return (
    <div className="inline-flex items-center rounded-md border border-brand-200 bg-white">
      <button
        type="button"
        aria-label="Sumažinti"
        disabled={disabled || value - step < min}
        onClick={() => commit(value - step)}
        className={`${btn} rounded-l-md text-brand-700 hover:bg-brand-50 disabled:opacity-30`}
      >
        −
      </button>
      <input
        type="number"
        inputMode="numeric"
        value={draft}
        min={min}
        step={step}
        max={max}
        disabled={disabled}
        onFocus={() => setEditing(true)}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
        }}
        onBlur={() => {
          setEditing(false);
          commit(parseInt(draft || "0", 10));
        }}
        className={`${box} border-x border-brand-100 py-1 text-center outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none`}
      />
      <button
        type="button"
        aria-label="Padidinti"
        disabled={disabled || value + step > max}
        onClick={() => commit(value + step)}
        className={`${btn} rounded-r-md text-brand-700 hover:bg-brand-50 disabled:opacity-30`}
      >
        +
      </button>
    </div>
  );
}
