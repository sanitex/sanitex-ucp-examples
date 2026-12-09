import Link from "next/link";
import { notFound } from "next/navigation";
import { getProduct } from "@/lib/ucp/catalog";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import {
  featuredVariant,
  isAvailable,
  plainDescription,
  productMeta,
  variantMeta,
} from "@/lib/ucp/display";
import { PriceTag } from "@/components/PriceTag";
import { ProductBadges, StockBadge } from "@/components/Badges";
import { AddToCartButton } from "@/components/AddToCartButton";
import { WishlistButton } from "@/components/WishlistButton";
import { hasWishlist, wishlistProductIds } from "@/lib/ucp/wishlist";
import { getSession } from "@/lib/ucp/session";
import { loginHref } from "@/lib/ucp/server";
import { productHref } from "@/lib/ucp/display";
import { quantityRule } from "@/lib/ucp/quantity";
import { storageBadge } from "@/lib/ucp/display";
import { formatAmount } from "@/lib/ucp/money";

export const dynamic = "force-dynamic";

export default async function ProductPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const store = await currentStore();
  const { id } = await params;
  const decoded = decodeURIComponent(id);

  const res = await getProduct(decoded).catch((e) => {
    rethrowControlFlow(e); // don't let a stale-token refresh redirect become a 404
    return null;
  });
  if (!res?.product) notFound();

  const product = res.product;
  const variant = featuredVariant(product);
  const meta = productMeta(product);
  const vMeta = variant ? variantMeta(variant) : {};
  const available = variant ? isAvailable(variant) : false;
  const images = (product.media ?? []).concat(variant?.media ?? []).filter(
    (m) => m.type === "image",
  );
  const storage = storageBadge(meta.storage_class);

  // The heart: only where the merchant advertises {vendor}.wishlist; a guest is sent to sign in.
  const wishlistOn = await hasWishlist(store);
  const signedIn = wishlistOn && !!(await getSession(store));
  const saved = signedIn
    ? await wishlistProductIds(store).catch((e) => {
        rethrowControlFlow(e);
        return new Set<string>();
      })
    : new Set<string>();
  const fee = meta.additional_fee;

  // Combine the merchant's attribute list with synthesized fields.
  const attributes = [
    ...(meta.origin_country ? [{ title: "Kilmės šalis", value: meta.origin_country }] : []),
    ...(variant?.sku ? [{ title: "Prekės kodas", value: variant.sku }] : []),
    ...(vMeta.measure_unit ? [{ title: "Matavimo vienetas", value: vMeta.measure_unit }] : []),
    ...(vMeta.packaging_amount != null
      ? [{ title: "Pakuotėje", value: String(vMeta.packaging_amount) }]
      : []),
    ...(vMeta.minimum_quantity != null && vMeta.minimum_quantity > 1
      ? [{ title: "Mažiausias užsakymas", value: `${vMeta.minimum_quantity} ${vMeta.measure_unit ?? "vnt."}` }]
      : []),
    ...(meta.attributes ?? []),
  ];

  return (
    <div className="mx-auto max-w-6xl px-4 py-6">
      <nav className="mb-4 text-sm text-gray-500">
        <Link href={store.href("/")} className="hover:text-brand-700">Pradžia</Link>
        <span className="mx-1">/</span>
        <span className="text-gray-700">{product.title}</span>
      </nav>

      <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
        {/* Gallery */}
        <div>
          <div className="relative flex aspect-square items-center justify-center overflow-hidden rounded-xl border border-gray-100 bg-white">
            <div className="absolute left-3 top-3 z-10">
              <ProductBadges product={product} />
            </div>
            {images[0] ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={images[0].url}
                alt={images[0].alt_text ?? product.title}
                className="h-full w-full object-contain p-4"
              />
            ) : (
              <span className="text-6xl text-gray-300" aria-hidden>{store.emoji}</span>
            )}
          </div>
          {images.length > 1 && (
            <div className="mt-3 grid grid-cols-5 gap-2">
              {images.slice(0, 5).map((m, i) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  key={i}
                  src={m.url}
                  alt={m.alt_text ?? ""}
                  className="aspect-square rounded-lg border border-gray-100 bg-white object-contain p-1"
                />
              ))}
            </div>
          )}
        </div>

        {/* Details */}
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{product.title}</h1>

          <div className="mt-4">{variant && <PriceTag variant={variant} size="lg" />}</div>

          <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
            {variant && <StockBadge variant={variant} />}
            {storage && (
              <span className={`rounded px-2 py-0.5 text-xs font-medium ${storage.className}`}>
                {storage.label}
              </span>
            )}
            {meta.made_on_demand && (
              <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-700">
                Gaminama pagal užsakymą
              </span>
            )}
            {meta.sales_type && meta.sales_type !== "regular" && (
              <span className="rounded bg-accent-500/10 px-2 py-0.5 text-xs font-medium text-accent-600">
                {meta.sales_type}
              </span>
            )}
          </div>

          {/* Officeday: ERP surcharge folded into the price (e.g. the media levy). */}
          {fee?.amount != null && fee.amount > 0 && (
            <p className="mt-2 text-xs text-gray-500">
              Į kainą įskaičiuotas {fee.title ?? "papildomas mokestis"}:{" "}
              {formatAmount(fee.amount, fee.currency ?? "EUR")}
            </p>
          )}

          <div className="mt-5 max-w-sm">
            {variant && (
              <AddToCartButton
                variantId={variant.id}
                disabled={!available}
                rule={quantityRule(variant)}
                companiesOnly={meta.sold_to_companies_only === true}
                managerOnly={variantMeta(variant).order_through_manager === true}
                layout="row"
              />
            )}
            {wishlistOn && (
              <div className="mt-3">
                <WishlistButton
                  productId={product.id}
                  initiallySaved={saved.has(product.id)}
                  loginHref={signedIn ? undefined : loginHref(store, productHref(store.key, product))}
                />
              </div>
            )}
          </div>

          {/* Variant picker */}
          {product.variants.length > 1 && (
            <div className="mt-6">
              <h2 className="mb-2 text-sm font-semibold text-gray-700">Pasirinkimai</h2>
              <div className="flex flex-wrap gap-2">
                {product.variants.map((v) => (
                  <Link
                    key={v.id}
                    href={store.href(`/product/${encodeURIComponent(v.id)}`)}
                    className={`rounded-lg border px-3 py-1.5 text-sm ${
                      v.id === variant?.id
                        ? "border-brand-500 bg-brand-50 text-brand-700"
                        : "border-gray-200 hover:border-brand-300"
                    }`}
                  >
                    {v.title}
                  </Link>
                ))}
              </div>
            </div>
          )}

          {/* Description */}
          {plainDescription(product) && (
            <div className="mt-6">
              <h2 className="mb-1 text-sm font-semibold text-gray-700">Aprašymas</h2>
              <p className="whitespace-pre-line text-sm text-gray-600">
                {plainDescription(product)}
              </p>
            </div>
          )}

          {/* Attributes */}
          {attributes.length > 0 && (
            <div className="mt-6">
              <h2 className="mb-2 text-sm font-semibold text-gray-700">Savybės</h2>
              <table className="w-full text-sm">
                <tbody>
                  {attributes.map((a, i) => (
                    <tr key={`${a.title}-${i}`} className="border-b border-gray-100">
                      <td className="py-1.5 pr-4 text-gray-500">{a.title}</td>
                      <td className="py-1.5 font-medium text-gray-800">{a.value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
