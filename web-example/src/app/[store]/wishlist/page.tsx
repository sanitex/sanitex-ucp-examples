import Link from "next/link";
import { notFound } from "next/navigation";
import { getWishlist, hasWishlist } from "@/lib/ucp/wishlist";
import { currentStore } from "@/lib/ucp/store-context";
import { ProductCard } from "@/components/ProductCard";
import { WishlistButton } from "@/components/WishlistButton";

export const dynamic = "force-dynamic";

// The buyer's wishlist for the ACTIVE context: one list for all private addresses, one per company address
// — switching context in the header shows another list, exactly as on the merchant's website. ucpRead()
// sends a guest to sign in: the list belongs to the buyer's account.
export default async function WishlistPage({
  searchParams,
}: {
  searchParams: Promise<{ cursor?: string }>;
}) {
  const store = await currentStore();
  if (!(await hasWishlist(store))) notFound();
  const { cursor } = await searchParams;
  const page = await getWishlist(store, cursor, 24);
  const total = page.pagination.total_count ?? page.items.length;

  if (page.items.length === 0 && !cursor) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16 text-center">
        <p className="text-5xl" aria-hidden>♡</p>
        <h1 className="mt-4 text-xl font-semibold text-gray-800">Norų sąrašas tuščias</h1>
        <p className="mt-2 text-gray-500">Prekės puslapyje paspauskite širdelę, ir prekė atsiras čia.</p>
        <Link
          href={store.href("/")}
          className="mt-6 inline-block rounded-lg bg-brand-600 px-5 py-3 font-medium text-white hover:bg-brand-700"
        >
          Į parduotuvę
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <h1 className="text-2xl font-semibold text-gray-900">Norų sąrašas</h1>
      <p className="mt-1 text-sm text-gray-500">
        {total} prek. · aktyvaus pristatymo konteksto sąrašas – tas pats, kurį matote {store.storefrontName}.
      </p>

      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {page.items.map((item) =>
          item.product ? (
            <div key={item.product_id} data-testid="wishlist-item" data-product-id={item.product_id} className="flex flex-col gap-2">
              <ProductCard product={item.product} />
              <WishlistButton productId={item.product_id} initiallySaved />
            </div>
          ) : (
            // Still on the list, but this context no longer sells it: say so and let the buyer remove it.
            <div
              key={item.product_id}
              data-testid="wishlist-item"
              data-product-id={item.product_id}
              className="flex flex-col justify-between gap-2 rounded-xl border border-dashed border-gray-200 bg-gray-50 p-3"
            >
              <div>
                <p className="font-mono text-xs text-gray-500">{item.product_id}</p>
                <p className="mt-1 text-sm text-gray-600">Šiame kontekste nebeparduodama.</p>
              </div>
              <WishlistButton productId={item.product_id} initiallySaved />
            </div>
          ),
        )}
      </div>

      <div className="mt-8 flex justify-center gap-3">
        {cursor && (
          <Link href={store.href("/wishlist")} className="rounded-lg border px-4 py-2 text-sm hover:bg-gray-50">
            ← Į pradžią
          </Link>
        )}
        {page.pagination.has_next_page && page.pagination.cursor && (
          <Link
            href={store.href(`/wishlist?cursor=${encodeURIComponent(page.pagination.cursor)}`)}
            className="rounded-lg border px-4 py-2 text-sm hover:bg-gray-50"
          >
            Daugiau →
          </Link>
        )}
      </div>
    </div>
  );
}
