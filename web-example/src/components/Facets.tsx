import Link from "next/link";
import { toMajor } from "@/lib/ucp/money";
import { currentStore } from "@/lib/ucp/store-context";

export interface FacetState {
  q?: string;
  categories: string[];
  min?: number; // minor units
  max?: number; // minor units
}

function buildSearchHref(
  searchPath: string,
  state: FacetState,
  overrides: Partial<FacetState>,
): string {
  const next = { ...state, ...overrides };
  const sp = new URLSearchParams();
  if (next.q) sp.set("q", next.q);
  for (const c of next.categories) sp.append("categories", c);
  if (next.min != null) sp.set("min", String(next.min));
  if (next.max != null) sp.set("max", String(next.max));
  const qs = sp.toString();
  return qs ? `${searchPath}?${qs}` : searchPath;
}

export async function Facets({
  state,
  categoryOptions,
}: {
  state: FacetState;
  categoryOptions: string[];
}) {
  const store = await currentStore();
  const searchPath = store.href("/search");
  const activeSet = new Set(state.categories);

  return (
    <aside className="w-full space-y-6">
      {categoryOptions.length > 0 && (
        <section>
          <h2 className="mb-2 text-sm font-semibold text-gray-800">Kategorijos</h2>
          <ul className="space-y-1">
            {categoryOptions.map((c) => {
              const active = activeSet.has(c);
              const nextCats = active
                ? state.categories.filter((x) => x !== c)
                : [...state.categories, c];
              return (
                <li key={c}>
                  <Link
                    href={buildSearchHref(searchPath, state, { categories: nextCats })}
                    className={`flex items-center gap-2 rounded px-1 py-0.5 text-sm ${
                      active ? "font-semibold text-brand-700" : "text-gray-600 hover:text-brand-700"
                    }`}
                  >
                    <span
                      className={`inline-flex h-4 w-4 items-center justify-center rounded border ${
                        active ? "border-brand-600 bg-brand-600 text-white" : "border-gray-300"
                      }`}
                      aria-hidden
                    >
                      {active ? "✓" : ""}
                    </span>
                    <span className="truncate">{c}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <section>
        <h2 className="mb-2 text-sm font-semibold text-gray-800">Kaina, €</h2>
        {/* Price filter — values are sent as minor units in context.currency. */}
        <form action={searchPath} method="get" className="flex items-center gap-2">
          {state.q && <input type="hidden" name="q" value={state.q} />}
          {state.categories.map((c) => (
            <input key={c} type="hidden" name="categories" value={c} />
          ))}
          <input
            type="number"
            name="min_eur"
            step="0.01"
            min="0"
            defaultValue={state.min != null ? toMajor(state.min, "EUR") : ""}
            placeholder="nuo"
            className="w-20 rounded border border-gray-300 px-2 py-1 text-sm"
          />
          <span className="text-gray-400">–</span>
          <input
            type="number"
            name="max_eur"
            step="0.01"
            min="0"
            defaultValue={state.max != null ? toMajor(state.max, "EUR") : ""}
            placeholder="iki"
            className="w-20 rounded border border-gray-300 px-2 py-1 text-sm"
          />
          <button
            type="submit"
            className="rounded bg-brand-600 px-2 py-1 text-sm text-white hover:bg-brand-700"
          >
            OK
          </button>
        </form>
      </section>

      {(state.categories.length > 0 || state.min != null || state.max != null) && (
        <Link
          href={buildSearchHref(searchPath, { q: state.q, categories: [] }, {})}
          className="inline-block text-sm text-accent-600 hover:underline"
        >
          Išvalyti filtrus
        </Link>
      )}
    </aside>
  );
}
