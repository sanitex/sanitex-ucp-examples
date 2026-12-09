import Link from "next/link";
import { getTotal, formatAmount } from "@/lib/ucp/money";
import { orderNumberOf, paymentOf } from "@/lib/ucp/vendor";
import { currentStore } from "@/lib/ucp/store-context";
import { RefreshCartBadge } from "@/components/RefreshCartBadge";
import type { Order } from "@/lib/ucp/types";

// Presentational result card, shared by the cookie-based /payment-result (latest
// remembered order) and the path-based /payment-result/[id] (the URL EveryPay
// actually returns the buyer to: return_url + "/{orderId}").
//
// Messaging matches the merchants' web result pages: a PLACED order is presented
// as "pateiktas — priimtas ir pradėtas vykdyti". We deliberately DON'T surface the
// raw payment status here (e.g. "Laukiama apmokėjimo" for an unsettled bank-link
// order): the storefronts don't either, and it reads to the buyer like a failure
// even though the order was accepted. The true payment status is still available
// on the order detail page (/orders/[id]).
export async function PaymentResultView({ order }: { order: Order | null }) {
  const store = await currentStore();
  const ns = store.vendorNs;
  const orderNumber = order ? orderNumberOf(order, ns) : undefined;
  const total = order ? getTotal(order.totals)?.amount : undefined;

  // The order read behind this page may have just consumed the cart (settled
  // payment) — refresh the client router once so the header badge re-reads it.
  const settled = order ? paymentOf(order, ns)?.status === "settled" : false;

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <RefreshCartBadge enabled={settled} />
      <p className="text-5xl" aria-hidden>{order ? "✅" : "🏦"}</p>
      <h1 className="mt-4 text-xl font-semibold text-gray-800">
        {order ? "Užsakymas pateiktas" : "Apmokėjimas apdorojamas"}
      </h1>

      {order ? (
        <div className="mt-3 w-full rounded-xl border border-gray-100 bg-white p-4 text-sm">
          <div className="flex items-center justify-between">
            <span className="text-gray-500">Užsakymas</span>
            <span className="font-medium text-gray-800">
              {orderNumber ?? `#${order.id.slice(0, 8)}`}
            </span>
          </div>
          {total != null && (
            <div className="mt-2 flex items-center justify-between">
              <span className="text-gray-500">Suma</span>
              <span className="font-semibold text-brand-800">
                {formatAmount(total, order.currency)}
              </span>
            </div>
          )}
          <p className="mt-3 text-xs text-gray-500">
            Jūsų užsakymas priimtas ir pradėtas vykdyti. Netrukus nurodytu adresu bus
            išsiųstas užsakymo patvirtinimo laiškas.
          </p>
        </div>
      ) : (
        <p className="mt-2 text-gray-500">
          Gavę patvirtinimą iš banko, pažymėsime jūsų užsakymą kaip apmokėtą.
          Užsakymus rasite skiltyje „Užsakymai“.
        </p>
      )}

      <div className="mt-6 flex gap-3">
        {order && (
          <Link
            href={store.href(`/orders/${encodeURIComponent(order.id)}`)}
            className="rounded-lg bg-brand-600 px-5 py-2.5 font-medium text-white hover:bg-brand-700"
          >
            Peržiūrėti užsakymą
          </Link>
        )}
        <Link
          href={store.href("/")}
          className="rounded-lg border border-gray-300 px-5 py-2.5 font-medium text-gray-700 hover:bg-gray-50"
        >
          Tęsti apsipirkimą
        </Link>
      </div>
      <Link href={store.href("/orders")} className="mt-3 text-sm text-brand-600 hover:underline">
        Visi užsakymai →
      </Link>
    </div>
  );
}
