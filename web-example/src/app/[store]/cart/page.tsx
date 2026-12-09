import Link from "next/link";
import { loadCart } from "@/lib/ucp/cart";
import { imageMapForIds, quantityRulesForIds } from "@/lib/ucp/catalog";
import { currentStore } from "@/lib/ucp/store-context";
import { splitMessages, isDiscountCodeMessage } from "@/lib/ucp/messages";
import {
  resolveUnmetOrder,
  pendingDeliveryConstraints,
  isMinOrderMessage,
} from "@/lib/ucp/constraints";
import { isPromotionalGift, realAmountOf } from "@/lib/ucp/vendor";
import { CartLineRow } from "@/components/CartLineRow";
import { MinOrderProgress } from "@/components/MinOrderProgress";
import { FreeDeliveryProgress } from "@/components/FreeDeliveryProgress";
import { TotalsTable } from "@/components/TotalsTable";
import { DiscountCodeForm } from "@/components/DiscountCodeForm";
import { HandoffCta } from "@/components/HandoffCta";
import { clearCartAction } from "@/lib/actions";

export const dynamic = "force-dynamic";

export default async function CartPage() {
  const store = await currentStore();
  const ns = store.vendorNs;
  const cart = await loadCart(store);
  const lineItems = cart?.line_items ?? [];
  const isEmpty = !cart || lineItems.length === 0;

  if (isEmpty) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16 text-center">
        <p className="text-5xl" aria-hidden>🛒</p>
        <h1 className="mt-4 text-xl font-semibold text-gray-800">Krepšelis tuščias</h1>
        <p className="mt-2 text-gray-500">Pridėkite prekių, kad galėtumėte užsisakyti.</p>
        <Link
          href={store.href("/")}
          className="mt-6 inline-block rounded-lg bg-brand-600 px-5 py-3 font-medium text-white hover:bg-brand-700"
        >
          Į parduotuvę
        </Link>
      </div>
    );
  }

  const currency = cart.currency;
  const { blocking, info } = splitMessages(cart.messages);

  // image_url is populated by the merchant; only catalog-lookup the stragglers.
  const missingImg = lineItems.filter((li) => !li.item.image_url).map((li) => li.item.id);
  const images = missingImg.length
    ? await imageMapForIds(missingImg).catch(() => ({}) as Record<string, string>)
    : ({} as Record<string, string>);

  // Minimums and steps come from the catalog, not the cart: without them the
  // stepper would happily ask for 25 of a box of 24, which the merchant's own
  // storefront never lets a buyer do (it adds and steps by the box) and which the
  // merchant would answer by revising the line.
  const rules = await quantityRulesForIds(lineItems.map((li) => li.item.id)).catch(
    () => ({}) as Awaited<ReturnType<typeof quantityRulesForIds>>,
  );

  // Minimum-order (gate) + free-delivery (info), from the merchant's structured numbers.
  const unmet = resolveUnmetOrder(cart, ns, cart.messages);
  const pendingFree = pendingDeliveryConstraints(cart, ns);
  // Blocking messages that aren't the min-order one (shown as a red note).
  const otherBlocking = blocking.filter((m) => !isMinOrderMessage(m));
  // Discount-code outcomes are rendered inside the code form, not as notes.
  const infoNotes = info.filter((m) => !isDiscountCodeMessage(m));
  const isBlocked = unmet.length > 0 || blocking.length > 0;
  const gifts = lineItems.filter((li) => isPromotionalGift(li, ns)).length;

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <h1 className="mb-4 text-xl font-semibold text-gray-800">Krepšelis</h1>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
        {/* Line items */}
        <div className="rounded-xl border border-gray-100 bg-white px-4">
          <div className="divide-y divide-gray-100">
            {lineItems.map((line) => (
              <CartLineRow
                key={line.id ?? line.item.id}
                line={line}
                currency={currency}
                imageUrl={images[line.item.id]}
                rule={rules[line.item.id]}
                gift={isPromotionalGift(line, ns)}
                amount={realAmountOf(line, ns)}
              />
            ))}
          </div>

          {gifts > 0 && (
            <p className="mb-3 rounded-lg bg-brand-50 p-3 text-xs text-brand-800">
              🎁 Akcijos dovana pridėta automatiškai — jos kiekio keisti negalima.
            </p>
          )}

          {otherBlocking.length > 0 && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {otherBlocking.map((m, i) => (
                <p key={i}>⚠ {m.content}</p>
              ))}
            </div>
          )}
          {infoNotes.length > 0 && (
            <div className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              {infoNotes.map((m, i) => (
                <p key={i}>ℹ {m.content}</p>
              ))}
            </div>
          )}

          <form action={clearCartAction} className="py-3">
            <button type="submit" className="text-sm text-gray-400 hover:text-red-500">
              Išvalyti krepšelį
            </button>
          </form>
        </div>

        {/* Summary */}
        <div className="space-y-4">
          <div className="rounded-xl border border-gray-100 bg-white p-4">
            {(unmet.length > 0 || pendingFree.length > 0) && (
              <div className="mb-3 space-y-2">
                {unmet.map((c, i) => (
                  <MinOrderProgress key={`min-${i}`} c={c} />
                ))}
                {pendingFree.map((c, i) => (
                  <FreeDeliveryProgress key={`free-${i}`} c={c} />
                ))}
              </div>
            )}

            {store.hasDiscountCodes && (
              <div className="mb-4">
                <DiscountCodeForm
                  target={{ kind: "cart" }}
                  discounts={cart.discounts}
                  currency={currency}
                  messages={cart.messages}
                />
              </div>
            )}

            <h2 className="mb-3 text-sm font-semibold text-gray-800">Suma</h2>
            <TotalsTable totals={cart.totals} currency={currency} />
            {isBlocked ? (
              <button
                type="button"
                disabled
                className="mt-4 w-full cursor-not-allowed rounded-lg bg-accent-500 px-4 py-3 font-semibold text-white opacity-50"
              >
                Atsiskaityti →
              </button>
            ) : (
              <Link
                href={store.href("/checkout/new")}
                prefetch={false}
                className="mt-4 block w-full rounded-lg bg-accent-500 px-4 py-3 text-center font-semibold text-white hover:bg-accent-600"
              >
                Atsiskaityti →
              </Link>
            )}
            {isBlocked && (
              <p className="mt-2 text-center text-xs text-red-500">
                Negalima tęsti, kol neįvykdytos sąlygos.
              </p>
            )}
            <Link
              href={store.href("/")}
              className="mt-2 block text-center text-sm text-brand-600 hover:underline"
            >
              Tęsti apsipirkimą
            </Link>
          </div>

          {store.hasStorefrontHandoff && cart.continue_url && (
            <HandoffCta url={cart.continue_url} storefrontName={store.storefrontName} />
          )}
        </div>
      </div>
    </div>
  );
}
