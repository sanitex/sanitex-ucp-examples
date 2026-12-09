"use client";

import { useEffect, useMemo, useState, useTransition } from "react";
import { switchContextAction } from "@/lib/actions";
import type { ContextsResponse, IdentityContext } from "@/lib/ucp/types";
import { useStore } from "./StoreProvider";

function labelOf(c: IdentityContext): string {
  return c.label || c.address || c.id;
}

// B2B context labels look like `UAB "Auto LT" — serv`; the part before the dash
// is the company, and several channels (addresses) share one company.
function companyOf(c: IdentityContext): string {
  const l = c.label ?? "";
  const dash = l.search(/[—–-]/);
  return dash > 0 ? l.slice(0, dash).trim() : l || c.id;
}

// B2C labels look like `delivery address — Bangų g. 1, Palanga`; prefer the
// concrete address for display.
function addressLine(c: IdentityContext): string {
  return c.address || c.label || c.id;
}

// Strip the channel suffix from a B2B label (`UAB "Auto LT" — serv` → `UAB "Auto LT"`).
function cleanName(label?: string, type?: "b2c" | "b2b"): string | undefined {
  if (!label) return undefined;
  if (type === "b2b") {
    const dash = label.search(/[—–-]/);
    return dash > 0 ? label.slice(0, dash).trim() : label;
  }
  return label;
}

export function ContextMenu({
  currentLabel,
  currentAddress,
  currentType,
}: {
  currentLabel?: string;
  currentAddress?: string;
  currentType?: "b2c" | "b2b";
}) {
  const store = useStore();
  const [open, setOpen] = useState(false);
  const [contexts, setContexts] = useState<IdentityContext[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [pending, startTransition] = useTransition();

  useEffect(() => {
    if (!open || contexts !== null) return;
    setLoading(true);
    fetch(store.href("/api/contexts"))
      .then((r) => (r.ok ? r.json() : { contexts: [] }))
      .then((d: ContextsResponse) => setContexts(d.contexts ?? []))
      .catch(() => setContexts([]))
      .finally(() => setLoading(false));
  }, [open, contexts, store]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  function choose(c: IdentityContext) {
    if (c.is_current) {
      setOpen(false);
      return;
    }
    startTransition(async () => {
      await switchContextAction(c.id, c.type, labelOf(c), c.address ?? undefined);
      // Invalidate the cached list so is_current is re-fetched fresh next open.
      setContexts(null);
      setOpen(false);
    });
  }

  const b2c = useMemo(() => (contexts ?? []).filter((c) => c.type === "b2c"), [contexts]);
  const companies = useMemo(() => {
    const b2b = (contexts ?? []).filter((c) => c.type === "b2b");
    const map = new Map<string, IdentityContext[]>();
    for (const c of b2b) {
      const key = companyOf(c);
      const arr = map.get(key) ?? [];
      arr.push(c);
      map.set(key, arr);
    }
    return Array.from(map.entries()).map(([name, items]) => ({ name, items }));
  }, [contexts]);

  const typeLabel =
    currentType === "b2b" ? "Įmonė" : currentType === "b2c" ? "Asmeninis" : null;
  const primary =
    currentType === "b2b"
      ? cleanName(currentLabel, "b2b") ?? currentAddress ?? "Pasirinkti adresą"
      : currentAddress ?? currentLabel ?? "Pasirinkti adresą";
  const secondary = currentType === "b2b" ? currentAddress : undefined;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex max-w-[13rem] items-center gap-1.5 rounded-md border border-brand-200 bg-brand-50/60 px-2.5 py-1.5 text-left text-xs text-brand-800 hover:border-brand-300 hover:bg-brand-50 lg:max-w-[18rem]"
        title={`${primary}${secondary ? ` · ${secondary}` : ""} — keisti`}
      >
        <span aria-hidden className="shrink-0">📍</span>
        <span className="min-w-0 flex-1">
          <span className="block text-[10px] uppercase leading-none text-brand-500">
            {typeLabel ?? "Pristatymas"}
          </span>
          <span className="block truncate font-medium leading-tight">{primary}</span>
          {secondary && (
            <span className="block truncate text-[11px] leading-tight text-gray-500">
              {secondary}
            </span>
          )}
        </span>
        <span aria-hidden className="shrink-0 text-brand-400">▾</span>
      </button>

      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center p-3 sm:items-center sm:p-4">
          <button
            type="button"
            aria-label="Uždaryti"
            onClick={() => setOpen(false)}
            className="absolute inset-0 bg-black/30"
          />
          {/* Panel: capped height with an internal scroll area. */}
          <div className="relative z-10 flex max-h-[85vh] w-full max-w-md flex-col overflow-hidden rounded-2xl bg-white shadow-xl">
            <div className="flex items-start justify-between border-b border-gray-100 p-4">
              <div>
                <h2 className="text-base font-semibold text-gray-800">
                  Pristatymo adresas / kontekstas
                </h2>
                <p className="mt-0.5 text-xs text-gray-500">
                  Keičiasi kainos, asortimentas ir apmokėjimo būdai.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-md p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-700"
                aria-label="Uždaryti"
              >
                ✕
              </button>
            </div>

            <div className={`flex-1 overflow-y-auto p-4 ${pending ? "opacity-60" : ""}`}>
              {loading ? (
                <p className="py-6 text-center text-sm text-gray-400">Kraunama…</p>
              ) : !contexts || contexts.length === 0 ? (
                <p className="py-6 text-center text-sm text-gray-400">Kontekstų nerasta.</p>
              ) : (
                <div className="space-y-5">
                  {companies.length > 0 && (
                    <section>
                      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                        Įmonės kanalai (B2B)
                      </h3>
                      <div className="space-y-2">
                        {companies.map((co) => (
                          <CompanyGroup
                            key={co.name}
                            name={co.name}
                            items={co.items}
                            onChoose={choose}
                            pending={pending}
                          />
                        ))}
                      </div>
                    </section>
                  )}

                  {b2c.length > 0 && (
                    <section>
                      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                        Asmeniniai adresai (B2C)
                      </h3>
                      <ul className="space-y-2">
                        {b2c.map((c) => (
                          <li key={c.id}>
                            <ContextRow
                              primary={addressLine(c)}
                              context={c}
                              onChoose={choose}
                              pending={pending}
                            />
                          </li>
                        ))}
                      </ul>
                    </section>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function CompanyGroup({
  name,
  items,
  onChoose,
  pending,
}: {
  name: string;
  items: IdentityContext[];
  onChoose: (c: IdentityContext) => void;
  pending: boolean;
}) {
  const hasCurrent = items.some((c) => c.is_current);
  const [open, setOpen] = useState(hasCurrent);

  return (
    <div className="overflow-hidden rounded-lg border border-gray-200">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-2 bg-gray-50 px-3 py-2 text-left hover:bg-gray-100"
      >
        <span className="flex items-center gap-2">
          <span aria-hidden>🏢</span>
          <span className="text-sm font-medium text-gray-800">{name}</span>
          <span className="rounded-full bg-white px-1.5 text-xs text-gray-500">
            {items.length}
          </span>
          {hasCurrent && (
            <span className="rounded-full bg-brand-600 px-2 py-0.5 text-[10px] font-medium text-white">
              Aktyvus
            </span>
          )}
        </span>
        <span aria-hidden className={`text-gray-400 transition ${open ? "rotate-180" : ""}`}>
          ▾
        </span>
      </button>
      {open && (
        <ul className="divide-y divide-gray-100 p-2">
          {items.map((c) => (
            <li key={c.id} className="py-1">
              <ContextRow
                primary={c.address || c.label || c.id}
                context={c}
                onChoose={onChoose}
                pending={pending}
                compact
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ContextRow({
  primary,
  context,
  onChoose,
  pending,
  compact = false,
}: {
  primary: string;
  context: IdentityContext;
  onChoose: (c: IdentityContext) => void;
  pending: boolean;
  compact?: boolean;
}) {
  return (
    <button
      type="button"
      disabled={pending || context.is_current}
      onClick={() => onChoose(context)}
      className={`flex w-full items-center justify-between gap-3 rounded-lg ${
        compact ? "px-2 py-1.5" : "border p-3"
      } text-left transition ${
        context.is_current
          ? compact
            ? "bg-brand-50"
            : "border-brand-500 bg-brand-50"
          : compact
            ? "hover:bg-gray-50"
            : "border-gray-200 hover:border-brand-300 hover:bg-gray-50"
      } disabled:cursor-default`}
    >
      <span className="min-w-0">
        <span className="block truncate text-sm text-gray-800">{primary}</span>
      </span>
      <span className="shrink-0 text-xs">
        {context.is_current ? (
          <span className="rounded-full bg-brand-600 px-2 py-0.5 font-medium text-white">
            Aktyvus
          </span>
        ) : !context.is_consented ? (
          <span className="text-gray-400">Reikia sutikimo →</span>
        ) : (
          <span className="text-brand-600">Pasirinkti →</span>
        )}
      </span>
    </button>
  );
}
