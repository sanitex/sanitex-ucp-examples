import Link from "next/link";
import type { Product } from "@/lib/ucp/types";
import {
  featuredImage,
  featuredVariant,
  isAvailable,
  productHref,
  productMeta,
  variantMeta,
} from "@/lib/ucp/display";
import { currentStore } from "@/lib/ucp/store-context";
import { quantityRule } from "@/lib/ucp/quantity";
import { PriceTag } from "./PriceTag";
import { ProductBadges, StockBadge } from "./Badges";
import { AddToCartButton } from "./AddToCartButton";

export async function ProductCard({ product }: { product: Product }) {
  const store = await currentStore();
  const variant = featuredVariant(product);
  const image = featuredImage(product);
  const href = productHref(store.key, product);
  const available = variant ? isAvailable(variant) : false;

  return (
    <div className="group flex flex-col rounded-xl border border-gray-100 bg-white p-3 transition hover:border-brand-200 hover:shadow-md">
      <Link href={href} className="relative block">
        <div className="absolute left-0 top-0 z-10">
          <ProductBadges product={product} />
        </div>
        <div className="flex aspect-square items-center justify-center overflow-hidden rounded-lg bg-gray-50">
          {image ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={image}
              alt={product.title}
              className="h-full w-full object-contain transition group-hover:scale-105"
              loading="lazy"
            />
          ) : (
            <span className="text-4xl text-gray-300" aria-hidden>
              {store.emoji}
            </span>
          )}
        </div>
      </Link>

      <Link href={href} className="mt-2 block">
        <h3 className="line-clamp-2 min-h-[2.6rem] text-sm font-medium text-gray-800 group-hover:text-brand-700">
          {product.title}
        </h3>
      </Link>

      <div className="mt-2">{variant && <PriceTag variant={variant} />}</div>

      {variant && (
        <p className="mt-1 text-xs">
          <StockBadge variant={variant} />
        </p>
      )}

      <div className="mt-auto pt-3">
        {variant && (
          <AddToCartButton
            variantId={variant.id}
            disabled={!available}
            rule={quantityRule(variant)}
            companiesOnly={productMeta(product).sold_to_companies_only === true}
            managerOnly={variantMeta(variant).order_through_manager === true}
          />
        )}
      </div>
    </div>
  );
}
