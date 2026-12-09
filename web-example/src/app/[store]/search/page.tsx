import Link from "next/link";
import { searchCatalog } from "@/lib/ucp/catalog";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import { ProductCard } from "@/components/ProductCard";
import { Facets, type FacetState } from "@/components/Facets";
import { SortSelect } from "@/components/SortSelect";
import { toMinor } from "@/lib/ucp/money";
import { featuredVariant } from "@/lib/ucp/display";
import type { Product, SearchFilters } from "@/lib/ucp/types";

function sortProducts(products: Product[], sort?: string): Product[] {
  if (!sort || sort === "relevance") return products;
  const priceOf = (p: Product) => featuredVariant(p)?.price.amount ?? 0;
  const copy = [...products];
  if (sort === "price_asc") copy.sort((a, b) => priceOf(a) - priceOf(b));
  else if (sort === "price_desc") copy.sort((a, b) => priceOf(b) - priceOf(a));
  else if (sort === "name") copy.sort((a, b) => a.title.localeCompare(b.title, "lt"));
  return copy;
}

export const dynamic = "force-dynamic";

type SP = Record<string, string | string[] | undefined>;

function asArray(v: string | string[] | undefined): string[] {
  if (!v) return [];
  return Array.isArray(v) ? v : [v];
}

function num(v: string | string[] | undefined): number | undefined {
  const s = Array.isArray(v) ? v[0] : v;
  if (s == null || s === "") return undefined;
  const n = Number(s);
  return Number.isFinite(n) ? n : undefined;
}

export default async function SearchPage({
  searchParams,
}: {
  searchParams: Promise<SP>;
}) {
  const store = await currentStore();
  const sp = await searchParams;
  const q = (Array.isArray(sp.q) ? sp.q[0] : sp.q)?.trim() || undefined;
  const categories = asArray(sp.categories);

  // Price: prefer the form's euro inputs, else canonical minor-unit params.
  const minEur = num(sp.min_eur);
  const maxEur = num(sp.max_eur);
  const min = minEur != null ? toMinor(minEur, "EUR") : num(sp.min);
  const max = maxEur != null ? toMinor(maxEur, "EUR") : num(sp.max);
  const cursor = Array.isArray(sp.cursor) ? sp.cursor[0] : sp.cursor;
  const sort = Array.isArray(sp.sort) ? sp.sort[0] : sp.sort;

  const filters: SearchFilters = {};
  if (categories.length) filters.categories = categories;
  if (min != null || max != null) {
    filters.price = {};
    if (min != null) filters.price.min = min;
    if (max != null) filters.price.max = max;
  }

  // Require at least a query or filters (UCP rejects an empty search).
  const hasCriteria = !!q || Object.keys(filters).length > 0;

  const result = hasCriteria
    ? await searchCatalog({
        query: q,
        filters: Object.keys(filters).length ? filters : undefined,
        pagination: { limit: 24, ...(cursor ? { cursor } : {}) },
      }).catch((e) => {
        rethrowControlFlow(e); // let the stale-token refresh redirect through
        return null;
      })
    : null;

  const products = sortProducts(result?.products ?? [], sort);

  // Aggregate category values from the result set for the facet rail.
  const categoryOptions = Array.from(
    new Set(
      products.flatMap((p) => (p.categories ?? []).map((c) => c.value)).filter(Boolean),
    ),
  ).slice(0, 15);

  const state: FacetState = { q, categories, min, max };

  // Build a "load more" href preserving everything but swapping the cursor.
  const nextHref = (() => {
    if (!result?.pagination?.has_next_page || !result.pagination.cursor) return null;
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    for (const c of categories) p.append("categories", c);
    if (min != null) p.set("min", String(min));
    if (max != null) p.set("max", String(max));
    p.set("cursor", result.pagination.cursor);
    return store.href(`/search?${p.toString()}`);
  })();

  return (
    <div className="mx-auto max-w-7xl px-4 py-6">
      <div className="grid grid-cols-1 gap-6 md:grid-cols-[220px_1fr]">
        <div className="hidden md:block">
          <Facets state={state} categoryOptions={categoryOptions} />
        </div>

        <div>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-baseline gap-3">
              <h1 className="text-xl font-semibold text-gray-800">
                {q ? `Paieška: „${q}“` : "Paieška"}
              </h1>
              {result?.pagination?.total_count != null && (
                <span className="text-sm text-gray-500">
                  {result.pagination.total_count} rezultatų
                </span>
              )}
            </div>
            {products.length > 0 && <SortSelect />}
          </div>

          {!hasCriteria ? (
            <EmptyHint example={store.hero.ctaQuery} />
          ) : products.length === 0 ? (
            <p className="rounded-lg border border-dashed border-gray-200 bg-white p-8 text-center text-gray-500">
              Pagal jūsų užklausą prekių nerasta. Pabandykite kitą paieškos žodį
              arba išvalykite filtrus.
            </p>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                {products.map((p) => (
                  <ProductCard key={p.id} product={p} />
                ))}
              </div>
              {nextHref && (
                <div className="mt-6 text-center">
                  <Link
                    href={nextHref}
                    className="inline-block rounded-lg border border-brand-300 bg-white px-6 py-3 font-medium text-brand-700 hover:bg-brand-50"
                  >
                    Rodyti daugiau
                  </Link>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function EmptyHint({ example }: { example: string }) {
  return (
    <div className="rounded-lg border border-dashed border-gray-200 bg-white p-8 text-center text-gray-500">
      Įveskite paieškos žodį, pvz. <span className="font-medium">„{example}“</span>,
      arba pasirinkite kategoriją viršuje.
    </div>
  );
}
