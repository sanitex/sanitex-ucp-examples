import Link from "next/link";
import { searchCatalog } from "@/lib/ucp/catalog";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import { ProductCard } from "@/components/ProductCard";
import type { Product } from "@/lib/ucp/types";

export const dynamic = "force-dynamic";

async function featured(query: string): Promise<Product[]> {
  try {
    const res = await searchCatalog({ query, pagination: { limit: 8 } });
    return res.products.slice(0, 8);
  } catch (e) {
    rethrowControlFlow(e); // a stale-token refresh redirect must not be swallowed
    return [];
  }
}

export default async function HomePage() {
  const store = await currentStore();
  const products = await featured(store.homeQuery);

  return (
    <div className="mx-auto max-w-7xl px-4 py-6">
      {/* Hero */}
      <section className="overflow-hidden rounded-2xl bg-gradient-to-br from-brand-600 to-brand-800 px-6 py-10 text-white sm:px-10 sm:py-14">
        <p className="text-xs font-semibold uppercase tracking-wide text-brand-100">
          {store.brand} · UCP
        </p>
        <h1 className="mt-1 max-w-2xl text-3xl font-bold sm:text-4xl">{store.hero.title}</h1>
        <p className="mt-3 max-w-xl text-brand-50">{store.hero.text}</p>
        <Link
          href={store.href(`/search?q=${encodeURIComponent(store.hero.ctaQuery)}`)}
          className="mt-6 inline-block rounded-lg bg-white px-5 py-3 font-semibold text-brand-700 hover:bg-brand-50"
        >
          Pradėti apsipirkimą →
        </Link>
      </section>

      {/* Category tiles */}
      <section className="mt-8">
        <h2 className="mb-3 text-lg font-semibold text-gray-800">Kategorijos</h2>
        <div className="grid grid-cols-3 gap-3 sm:grid-cols-3 md:grid-cols-9">
          {store.categories.map((c) => (
            <Link
              key={c.term}
              href={store.href(`/search?q=${encodeURIComponent(c.term)}`)}
              className="flex flex-col items-center gap-2 rounded-xl border border-gray-100 bg-white p-4 text-center text-sm text-gray-700 transition hover:border-brand-200 hover:shadow-sm"
            >
              <span className="text-2xl" aria-hidden>
                {c.emoji}
              </span>
              <span className="leading-tight">{c.label}</span>
            </Link>
          ))}
        </div>
      </section>

      {/* Featured */}
      {products.length > 0 && (
        <section className="mt-10">
          <div className="mb-3 flex items-baseline justify-between">
            <h2 className="text-lg font-semibold text-gray-800">Populiaru</h2>
            <Link
              href={store.href(`/search?q=${encodeURIComponent(store.homeQuery)}`)}
              className="text-sm text-brand-600 hover:underline"
            >
              Visi →
            </Link>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {products.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
