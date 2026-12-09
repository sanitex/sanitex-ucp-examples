"use client";

import { useTransition } from "react";
import { switchContextAction } from "@/lib/actions";
import type { IdentityContext } from "@/lib/ucp/types";

export function ContextSwitcher({ contexts }: { contexts: IdentityContext[] }) {
  const [pending, startTransition] = useTransition();

  const b2c = contexts.filter((c) => c.type === "b2c");
  const b2b = contexts.filter((c) => c.type === "b2b");

  function choose(c: IdentityContext) {
    if (c.is_current) return;
    startTransition(async () => {
      await switchContextAction(c.id, c.type, c.label || c.address || c.id, c.address ?? undefined);
    });
  }

  return (
    <div className="space-y-5">
      {b2b.length > 0 && (
        <Group title="Įmonės kanalai (B2B)" items={b2b} onChoose={choose} pending={pending} />
      )}
      {b2c.length > 0 && (
        <Group title="Asmeniniai adresai (B2C)" items={b2c} onChoose={choose} pending={pending} />
      )}
    </div>
  );
}

function Group({
  title,
  items,
  onChoose,
  pending,
}: {
  title: string;
  items: IdentityContext[];
  onChoose: (c: IdentityContext) => void;
  pending: boolean;
}) {
  return (
    <div>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
        {title}
      </h3>
      <ul className="space-y-2">
        {items.map((c) => (
          <li key={c.id}>
            <button
              type="button"
              disabled={pending || c.is_current}
              onClick={() => onChoose(c)}
              className={`flex w-full items-start justify-between gap-3 rounded-lg border p-3 text-left transition ${
                c.is_current
                  ? "border-brand-500 bg-brand-50"
                  : "border-gray-200 hover:border-brand-300 hover:bg-gray-50"
              } disabled:cursor-default`}
            >
              <span>
                <span className="block text-sm font-medium text-gray-800">
                  {c.label ?? c.id}
                </span>
                {c.address && (
                  <span className="block text-xs text-gray-500">{c.address}</span>
                )}
              </span>
              <span className="shrink-0 text-xs">
                {c.is_current ? (
                  <span className="rounded-full bg-brand-600 px-2 py-0.5 font-medium text-white">
                    Aktyvus
                  </span>
                ) : !c.is_consented ? (
                  <span className="text-gray-400">Reikia sutikimo →</span>
                ) : (
                  <span className="text-brand-600">Pasirinkti →</span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
