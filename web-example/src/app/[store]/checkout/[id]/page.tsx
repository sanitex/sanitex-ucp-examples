import Link from "next/link";
import { redirect } from "next/navigation";
import { getCheckout } from "@/lib/ucp/checkout";
import { UcpError } from "@/lib/ucp/client";
import { loadCart } from "@/lib/ucp/cart";
import { imageMapForIds } from "@/lib/ucp/catalog";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import { paymentOptions } from "@/lib/ucp/payment";
import {
  splitMessages,
  isDeliveryDayMessage,
  isDiscountCodeMessage,
  isGuestDetailsMessage,
  isHandoffMessage,
} from "@/lib/ucp/messages";
import {
  resolveUnmetOrder,
  pendingDeliveryConstraints,
  isMinOrderMessage,
} from "@/lib/ucp/constraints";
import { isPromotionalGift, realAmountOf, vendorContextOf } from "@/lib/ucp/vendor";
import { formatQuantity } from "@/lib/ucp/quantity";
import { MinOrderProgress } from "@/components/MinOrderProgress";
import { FreeDeliveryProgress } from "@/components/FreeDeliveryProgress";
import { getSession } from "@/lib/ucp/session";
import { fetchUserInfo } from "@/lib/ucp/auth";
import type { Buyer } from "@/lib/ucp/types";
import { TotalsTable } from "@/components/TotalsTable";
import { BuyerForm } from "@/components/BuyerForm";
import { PaymentOptions } from "@/components/PaymentOptions";
import { FulfillmentOptions } from "@/components/FulfillmentOptions";
import { DiscountCodeForm } from "@/components/DiscountCodeForm";
import { HandoffCta } from "@/components/HandoffCta";
import { formatAmount } from "@/lib/ucp/money";

export const dynamic = "force-dynamic";

const LINK_LABELS: Record<string, string> = {
  privacy_policy: "Privatumo politika",
  terms_of_service: "Paslaugų sąlygos",
  refund_policy: "Grąžinimo politika",
  shipping_policy: "Pristatymo sąlygos",
  faq: "DUK",
};

export default async function CheckoutPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const store = await currentStore();
  const ns = store.vendorNs;
  const { id } = await params;
  let checkout;
  try {
    checkout = await getCheckout(decodeURIComponent(id));
  } catch (e) {
    // Stale checkout after a context switch (the merchant rejects the
    // cross-context read) or an expired session → go to the cart.
    if (e instanceof UcpError && (e.status === 403 || e.status === 404)) {
      redirect(store.href("/cart"));
    }
    throw e;
  }

  // A checkout belongs to the context it was created under. If the buyer
  // switched address/context, this session is stale — send them to the new
  // context's cart instead of showing the old checkout.
  const session = await getSession(store);
  const checkoutContextId = vendorContextOf(checkout, ns)?.context_id;
  if (
    session?.context_id &&
    checkoutContextId &&
    session.context_id !== checkoutContextId
  ) {
    redirect(store.href("/cart"));
  }

  // Officeday: no session on a guest-friendly store = a GUEST checkout. The API
  // takes no guest contact details and refuses a guest /complete — the buyer
  // finishes in the storefront via continue_url.
  const isGuest = !session && store.allowsGuest;

  const currency = checkout.currency;
  const payOptions = paymentOptions(checkout);

  // ePromo puts the minimum-order (and similar) blocker on the CART, not the
  // checkout — so read the cart's messages too and gate on the combined set.
  const cart = await loadCart(store).catch((e) => {
    rethrowControlFlow(e); // let the stale-token refresh redirect through
    return null;
  });
  const missingImg = checkout.line_items
    .filter((li) => !li.item.image_url)
    .map((li) => li.item.id);
  const images = missingImg.length
    ? await imageMapForIds(missingImg).catch(() => ({}) as Record<string, string>)
    : ({} as Record<string, string>);

  // Minimum-order (gate) + free-delivery (info) from the merchant's structured
  // numbers. Constraints sit on the checkout; fall back to the cart (and its message).
  const unmet =
    resolveUnmetOrder(checkout, ns, checkout.messages).length > 0
      ? resolveUnmetOrder(checkout, ns, checkout.messages)
      : cart
        ? resolveUnmetOrder(cart, ns, cart.messages)
        : [];
  const pendingFree =
    pendingDeliveryConstraints(checkout, ns).length > 0
      ? pendingDeliveryConstraints(checkout, ns)
      : cart
        ? pendingDeliveryConstraints(cart, ns)
        : [];

  // A delivery option must be chosen for every fulfillment group before we can
  // place the order (Officeday lists delivery days; ePromo auto-assigns).
  const groups = (checkout.fulfillment?.methods ?? []).flatMap((m) => m.groups ?? []);
  const fulfillmentSelected =
    groups.length === 0 || groups.every((g) => !!g.selected_option_id);
  // Blocking messages from the merchant (e.g. minimum-order-not-met) gate
  // completion. The min-order message rides on the cart, so combine both sources.
  const { blocking: blockingMessages, info: infoMessages } = splitMessages(
    checkout.messages,
    cart?.messages,
  );
  // Min-order blockers render as a progress bar, the delivery-day prompt as the
  // day picker, other blockers as a red note.
  const otherBlocking = blockingMessages.filter(
    (m) => !isMinOrderMessage(m) && !isDeliveryDayMessage(m),
  );
  const infoNotes = infoMessages.filter(
    (m) => !isDiscountCodeMessage(m) && !isHandoffMessage(m) && !isGuestDetailsMessage(m),
  );
  const handoff = store.hasStorefrontHandoff ? checkout.continue_url : undefined;

  const canComplete =
    checkout.status !== "canceled" &&
    checkout.status !== "completed" &&
    fulfillmentSelected &&
    unmet.length === 0 &&
    blockingMessages.length === 0;

  // Delivery fee from the totals breakdown (when the merchant auto-assigns delivery).
  const deliveryFee = checkout.totals.find((t) => t.type === "fulfillment")?.amount;

  // Prefill contacts from the signed-in account (the merchant already holds them
  // via the context); the buyer is optional, so this is just a convenience.
  let initialBuyer: Buyer | undefined = checkout.buyer;
  if (!initialBuyer?.email && session) {
    const ui = await fetchUserInfo(store, session.access_token).catch(() => null);
    if (ui) {
      initialBuyer = {
        first_name: ui.given_name ?? initialBuyer?.first_name,
        last_name: ui.family_name ?? initialBuyer?.last_name,
        email: ui.email ?? initialBuyer?.email,
        phone_number: ui.phone_number ?? initialBuyer?.phone_number,
      };
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <h1 className="mb-4 text-xl font-semibold text-gray-800">Atsiskaitymas</h1>

      {checkout.status === "completed" && checkout.order && (
        <div className="mb-4 rounded-lg bg-brand-50 p-4 text-sm text-brand-800">
          ✅ Šis užsakymas jau pateiktas.{" "}
          <Link
            href={store.href(`/orders/${encodeURIComponent(checkout.order.id)}`)}
            className="font-semibold underline"
          >
            Peržiūrėti užsakymą →
          </Link>
        </div>
      )}

      {checkout.status === "requires_escalation" && checkout.continue_url && !handoff && (
        <div className="mb-4 rounded-lg bg-amber-50 p-4 text-sm text-amber-800">
          Užsakymui užbaigti reikia papildomo patvirtinimo.{" "}
          <a href={checkout.continue_url} className="font-semibold underline">
            Tęsti {store.brand} →
          </a>
        </div>
      )}

      {otherBlocking.length > 0 && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {otherBlocking.map((m, i) => (
            <p key={i}>⚠ {m.content ?? "Užsakymo pateikti negalima."}</p>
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px]">
        {/* Left: delivery + buyer + payment */}
        <div className="space-y-6">
          <section className="rounded-xl border border-gray-100 bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-gray-800">Pristatymas</h2>
            {isGuest && handoff ? (
              // A guest commits nothing here: the handoff carries the basket id alone, so
              // the day, the time and the delivery price are all decided at the merchant.
              // Showing days would offer a choice that is dropped, and showing a fee would
              // quote a price this checkout does not set.
              <div className="flex items-start gap-3 rounded-lg bg-brand-50 p-3 text-sm">
                <span aria-hidden>🚚</span>
                <p className="text-gray-700">
                  Pristatymo dieną, laiką ir kainą pasirinksite bei matysite{" "}
                  {store.storefrontName} svetainėje, užbaigdami užsakymą.
                </p>
              </div>
            ) : checkout.fulfillment?.methods?.length ? (
              // Selectable methods / days / slots (Officeday always, ePromo if it ever does).
              <FulfillmentOptions
                checkoutId={checkout.id}
                fulfillment={checkout.fulfillment}
                currency={currency}
              />
            ) : (
              <div className="flex items-start gap-3 rounded-lg bg-brand-50 p-3 text-sm">
                <span aria-hidden>🚚</span>
                <div>
                  <p className="text-gray-700">
                    Pristatoma artimiausiu galimu laiku į pasirinktą adresą.
                    Datą priskiria {store.brand}.
                  </p>
                  {deliveryFee != null && (
                    <p className="mt-1 text-gray-600">
                      Pristatymo mokestis:{" "}
                      <span className="font-semibold text-brand-800">
                        {formatAmount(deliveryFee, currency)}
                      </span>
                    </p>
                  )}
                </div>
              </div>
            )}
          </section>

          {isGuest ? (
            <section className="rounded-xl border border-gray-100 bg-white p-5">
              <h2 className="mb-2 text-sm font-semibold text-gray-800">Gavėjo kontaktai</h2>
              <p className="text-xs text-gray-500">
                Perkant kaip svečiui, kontaktai ir pristatymo adresas įvedami{" "}
                {store.storefrontName} svetainėje užbaigiant užsakymą — per UCP jie
                nesaugomi. Arba{" "}
                <Link
                  href={`${store.href("/login")}?return=${encodeURIComponent(store.href(`/checkout/${checkout.id}`))}`}
                  className="font-medium text-brand-600 underline"
                >
                  prisijunkite
                </Link>{" "}
                ir užbaikite užsakymą čia.
              </p>
            </section>
          ) : (
            <details className="group rounded-xl border border-gray-100 bg-white p-5">
              <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-semibold text-gray-800">
                <span>
                  Gavėjo kontaktai{" "}
                  <span className="font-normal text-gray-400">(nebūtina)</span>
                </span>
                <span className="text-xs font-normal text-brand-600 group-open:hidden">
                  Keisti →
                </span>
              </summary>
              <p className="mb-3 mt-3 text-xs text-gray-500">
                Užsakymas pristatomas pagal aktyvų kontekstą — kontaktai paimami iš
                jūsų {store.brand} paskyros. Keiskite tik jei reikia kitų gavėjo kontaktų.
              </p>
              <BuyerForm checkoutId={checkout.id} initial={initialBuyer} />
            </details>
          )}

          <section className="rounded-xl border border-gray-100 bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-gray-800">Apmokėjimo būdas</h2>
            {isGuest && handoff ? (
              <HandoffCta
                url={handoff}
                storefrontName={store.storefrontName}
                primary
                title="Užbaigti užsakymą officeday.lt svetainėje"
                text="Svečio užsakymas apmokamas pardavėjo svetainėje: ten prisijungsite arba nurodysite el. paštą ir telefoną, pasirinksite pristatymo dieną ir apmokėsite. Perduodamas krepšelis — pristatymo dienos pasirinkimas su juo nekeliauja."
              />
            ) : (
              <PaymentOptions
                checkoutId={checkout.id}
                options={payOptions}
                canComplete={canComplete}
                handoffUrl={handoff}
                storefrontName={store.storefrontName}
              />
            )}
          </section>
        </div>

        {/* Right: order summary */}
        <div className="space-y-4">
          <div className="rounded-xl border border-gray-100 bg-white p-5">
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
            <h2 className="mb-3 text-sm font-semibold text-gray-800">Užsakymas</h2>
            <ul className="mb-4 space-y-3 text-sm">
              {checkout.line_items.map((li) => {
                const img = images[li.item.id] ?? li.item.image_url;
                const gift = isPromotionalGift(li, ns);
                const real = realAmountOf(li, ns);
                const lineTotal = li.totals?.find((t) => t.type === "total")?.amount ?? (li.item.price ?? 0) * li.quantity;
                return (
                  <li key={li.id ?? li.item.id} className="flex items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-md bg-gray-50">
                      {img ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={img} alt="" className="h-full w-full object-contain" />
                      ) : (
                        <span className="text-base text-gray-300" aria-hidden>{gift ? "🎁" : store.emoji}</span>
                      )}
                    </div>
                    <span className="flex-1 text-gray-600">
                      {li.item.title ?? li.item.id}
                      <span className="text-gray-400"> × {real != null ? formatQuantity(real) : li.quantity}</span>
                      {gift && (
                        <span className="ml-1 rounded bg-brand-50 px-1.5 py-0.5 text-[10px] font-medium text-brand-700">
                          dovana
                        </span>
                      )}
                    </span>
                    {li.item.price != null && (
                      <span className="shrink-0 text-gray-800">
                        {formatAmount(lineTotal, currency)}
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>

            {store.hasDiscountCodes && checkout.status !== "completed" && (
              <div className="mb-4">
                <DiscountCodeForm
                  target={{ kind: "checkout", id: checkout.id }}
                  discounts={checkout.discounts}
                  currency={currency}
                  messages={checkout.messages}
                />
              </div>
            )}

            <TotalsTable
              totals={checkout.totals}
              currency={currency}
              // The grand total goes too: it already contains the delivery this
              // checkout does not price, so showing it would state a payable sum
              // that is neither ours to set nor the one the buyer will be charged.
              hideTypes={isGuest && handoff ? ["fulfillment", "total"] : undefined}
              footnote={
                isGuest && handoff
                  ? `Pristatymo kainą ir galutinę sumą matysite ${store.storefrontName} svetainėje, pasirinkę pristatymo laiką.`
                  : undefined
              }
            />
          </div>

          {checkout.links && checkout.links.length > 0 && (
            <div className="rounded-xl border border-gray-100 bg-white p-4 text-xs text-gray-500">
              {checkout.links.map((l) => (
                <a
                  key={l.url}
                  href={l.url}
                  target="_blank"
                  rel="noreferrer"
                  className="mr-3 inline-block hover:text-brand-700 hover:underline"
                >
                  {l.title ?? LINK_LABELS[l.type] ?? l.type}
                </a>
              ))}
            </div>
          )}

          <Link href={store.href("/cart")} className="block text-center text-sm text-brand-600 hover:underline">
            ← Grįžti į krepšelį
          </Link>
        </div>
      </div>
    </div>
  );
}
