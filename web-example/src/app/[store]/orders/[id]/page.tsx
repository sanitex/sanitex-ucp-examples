import Link from "next/link";
import { getOrder } from "@/lib/ucp/orders";
import { imageMapForIds } from "@/lib/ucp/catalog";
import { reorderAction } from "@/lib/actions";
import { formatAmount, getSubtotal, getTotal, totalLabel } from "@/lib/ucp/money";
import { orderStatus, orderStep, eventLabel } from "@/lib/ucp/order-status";
import { isVendorTotal, orderNumberOf, paymentOf, realAmountOf } from "@/lib/ucp/vendor";
import { formatQuantity } from "@/lib/ucp/quantity";
import { currentStore } from "@/lib/ucp/store-context";
import { StatusStepper } from "@/components/StatusStepper";
import { RefreshCartBadge } from "@/components/RefreshCartBadge";
import type { Expectation, PostalAddress } from "@/lib/ucp/types";

export const dynamic = "force-dynamic";

const METHOD_LABELS: Record<string, string> = {
  shipping: "Pristatymas",
  pickup: "Atsiėmimas",
  digital: "Skaitmeninis",
};

function fmtAddress(a?: PostalAddress): string {
  if (!a) return "";
  return [a.street_address, a.postal_code, a.address_locality, a.address_country]
    .filter(Boolean)
    .join(", ");
}

export default async function OrderDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ placed?: string }>;
}) {
  const store = await currentStore();
  const ns = store.vendorNs;
  const { id } = await params;
  const { placed } = await searchParams;
  const order = await getOrder(decodeURIComponent(id));
  const currency = order.currency;

  const paymentStatus = paymentOf(order, ns)?.status;
  const awaitingPayment = paymentStatus === "pending";
  const paymentFailed = paymentStatus === "failed";

  const st = orderStatus(order, ns);
  const step = orderStep(order, ns);
  const orderNumber = orderNumberOf(order, ns) ?? order.label ?? `#${order.id.slice(0, 8)}`;

  const images = await imageMapForIds(order.line_items.map((li) => li.item.id)).catch(
    () => ({}) as Record<string, string>,
  );

  const subtotal = getSubtotal(order.totals)?.amount;
  const tax = order.totals.find((t) => t.type === "tax")?.amount;
  const fulfillment = order.totals.find((t) => t.type === "fulfillment")?.amount;
  const discount = order.totals.find((t) => t.type === "discount")?.amount;
  const total = getTotal(order.totals)?.amount;

  const reorder = reorderAction.bind(null, order.id);

  // A settled payment means the backend consumed the ordered items from the cart —
  // nudge the client router once so the header badge re-reads the live count.
  const settled = paymentStatus != null && !awaitingPayment && !paymentFailed;

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <RefreshCartBadge enabled={settled} />
      {/* Breadcrumb */}
      <nav className="mb-3 flex items-center gap-1 text-sm text-gray-500">
        <Link href={store.href("/")} className="hover:text-brand-700">🏠</Link>
        <span>/</span>
        <Link href={store.href("/orders")} className="hover:text-brand-700">Užsakymai</Link>
        <span>/</span>
        <span className="text-gray-700">{orderNumber}</span>
      </nav>

      {placed && !awaitingPayment && (
        <div className="mb-4 rounded-lg bg-brand-50 p-4 text-brand-800">
          ✅ Ačiū! Jūsų užsakymas pateiktas.
        </div>
      )}

      {awaitingPayment && (
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          ⏳ Užsakymas pateiktas, bet dar <b>neapmokėtas</b>. Užbaikite apmokėjimą
          banke — gavę patvirtinimą, atnaujinsime būseną.
        </div>
      )}

      {paymentFailed && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          ⚠ Apmokėjimas nepavyko. Bandykite užsakyti dar kartą.
        </div>
      )}

      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900">Užsakymas: {orderNumber}</h1>
        <span className={`mt-2 inline-block rounded-full px-3 py-1 text-sm font-medium ${st.className}`}>
          {st.label}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px]">
        {/* Items + fulfillment */}
        <div className="space-y-6">
          <section>
            <h2 className="mb-3 text-sm font-semibold text-gray-800">
              Prekės jūsų užsakyme ({order.line_items.length})
            </h2>
            <div className="overflow-hidden rounded-xl border border-gray-100 bg-white">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 text-left text-xs uppercase text-gray-400">
                    <th className="px-4 py-3 font-medium">Produktas</th>
                    <th className="px-4 py-3 font-medium">Kiekis</th>
                    <th className="px-4 py-3 font-medium">Kaina</th>
                    <th className="px-4 py-3 text-right font-medium">Suma</th>
                  </tr>
                </thead>
                <tbody>
                  {order.line_items.map((li) => {
                    const img = li.item.image_url ?? images[li.item.id];
                    const lineTotal =
                      li.totals.find((t) => t.type === "total")?.amount ??
                      li.totals.find((t) => t.type === "subtotal")?.amount ??
                      (li.item.price ?? 0) * li.quantity.total;
                    const real = realAmountOf(li, ns);
                    return (
                      <tr key={li.id} className="border-b border-gray-50 last:border-0">
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-3">
                            <div className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-gray-50">
                              {img ? (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img src={img} alt="" className="h-full w-full object-contain" />
                              ) : (
                                <span className="text-xl text-gray-300" aria-hidden>{store.emoji}</span>
                              )}
                            </div>
                            <div>
                              <p className="font-medium text-gray-800">{li.item.title ?? li.item.id}</p>
                              <p className="text-xs text-gray-400">{li.item.id}</p>
                            </div>
                          </div>
                        </td>
                        <td className="px-4 py-3 text-gray-700">{real != null ? formatQuantity(real) : `${li.quantity.total} vnt.`}</td>
                        <td className="px-4 py-3 font-medium text-gray-800">
                          {li.item.price != null ? `${formatAmount(li.item.price, currency)}/vnt.` : "—"}
                        </td>
                        <td className="px-4 py-3 text-right font-semibold text-gray-900">
                          {formatAmount(lineTotal, currency)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Delivery expectations */}
          {order.fulfillment?.expectations && order.fulfillment.expectations.length > 0 && (
            <section className="rounded-xl border border-gray-100 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-gray-800">Pristatymas</h2>
              <div className="space-y-3">
                {order.fulfillment.expectations.map((e: Expectation) => (
                  <div key={e.id} className="rounded-lg bg-gray-50 p-3 text-sm">
                    <p className="font-medium text-gray-800">
                      {METHOD_LABELS[e.method_type] ?? e.method_type}
                    </p>
                    {e.description && <p className="text-gray-600">{e.description}</p>}
                    {fmtAddress(e.destination) && (
                      <p className="text-gray-500">{fmtAddress(e.destination)}</p>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Status history */}
          {order.fulfillment?.events && order.fulfillment.events.length > 0 && (
            <section className="rounded-xl border border-gray-100 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-gray-800">Būsenos istorija</h2>
              <ol className="space-y-3">
                {[...order.fulfillment.events]
                  .sort((a, b) => (a.occurred_at < b.occurred_at ? 1 : -1))
                  .map((ev) => (
                    <li key={ev.id} className="flex gap-3">
                      <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-brand-500" />
                      <div className="text-sm">
                        <p className="font-medium text-gray-800">{eventLabel(ev.type)}</p>
                        <p className="text-xs text-gray-500">
                          {new Date(ev.occurred_at).toLocaleString("lt-LT")}
                        </p>
                        {ev.tracking_url && (
                          <a href={ev.tracking_url} target="_blank" rel="noreferrer" className="text-brand-600 hover:underline">
                            Sekti siuntą{ev.carrier ? ` (${ev.carrier})` : ""} →
                          </a>
                        )}
                      </div>
                    </li>
                  ))}
              </ol>
            </section>
          )}

          {order.adjustments && order.adjustments.length > 0 && (
            <section className="rounded-xl border border-gray-100 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-gray-800">Korekcijos</h2>
              <ul className="space-y-2 text-sm">
                {order.adjustments.map((a) => (
                  <li key={a.id} className="flex justify-between">
                    <span className="text-gray-600">{a.description ?? a.type} ({a.status})</span>
                    {a.totals && (
                      <span className="text-gray-800">
                        {formatAmount(
                          a.totals.find((t) => t.type === "total")?.amount ??
                            a.totals.reduce((s, t) => s + t.amount, 0),
                          currency,
                        )}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        {/* Sidebar: status stepper + summary */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-gray-100 bg-white p-5">
            <p className="mb-4 text-center text-sm font-medium text-gray-500">{orderNumber}</p>
            <h2 className="mb-4 text-center text-base font-semibold text-gray-800">
              Užsakymo statusas
            </h2>
            <StatusStepper activeStep={step} />
          </div>

          <div className="rounded-2xl border border-gray-100 bg-white p-5">
            <h2 className="mb-4 text-center text-base font-semibold text-gray-800">
              Užsakymo suvestinė
            </h2>
            <dl className="space-y-2 text-sm">
              {/* B2C prices are VAT-inclusive (tax line is 0) — a "be PVM" label would be
                  wrong there, so keep the subtotal label neutral and show the VAT row only
                  when the backend actually broke VAT out (B2B net pricing). */}
              {subtotal != null && (
                <Row label="Suma" value={formatAmount(subtotal, currency)} />
              )}
              {discount != null && discount !== 0 && (
                <Row label="Nuolaida" value={formatAmount(discount, currency)} />
              )}
              {fulfillment != null && fulfillment !== 0 && (
                <Row label="Pristatymas" value={formatAmount(fulfillment, currency)} />
              )}
              {tax != null && tax !== 0 && (
                <Row label="PVM" value={formatAmount(tax, currency)} />
              )}
              {/* Vendor fee lines (packaging, tare, media levy, gift cards …) so the rows
                  visibly add up to the total. */}
              {order.totals
                .filter((t) => isVendorTotal(t.type, ns) && t.amount !== 0)
                .map((t) => (
                  <Row key={t.type + (t.display_text ?? "")} label={totalLabel(t)} value={formatAmount(t.amount, currency)} />
                ))}
              {total != null && (
                <div className="mt-2 flex items-baseline justify-between border-t border-gray-200 pt-3">
                  <dt className="text-base font-bold text-gray-900">Iš viso (su PVM)</dt>
                  <dd className="text-base font-bold text-gray-900">
                    {formatAmount(total, currency)}
                  </dd>
                </div>
              )}
            </dl>

            <form action={reorder} className="mt-4">
              <button
                type="submit"
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-3 font-semibold text-white hover:bg-brand-700"
              >
                🔁 Pakartotinai užsakyti
              </button>
            </form>
          </div>

          {order.permalink_url && (
            <a
              href={order.permalink_url}
              target="_blank"
              rel="noreferrer"
              className="block rounded-lg border border-gray-200 bg-white p-3 text-center text-sm text-brand-700 hover:bg-brand-50"
            >
              Peržiūrėti {store.storefrontName} svetainėje →
            </a>
          )}
        </div>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between">
      <dt className="text-gray-500">{label}</dt>
      <dd className="font-medium text-gray-800">{value}</dd>
    </div>
  );
}
