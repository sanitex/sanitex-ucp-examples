import Link from "next/link";
import { getOrder, readOrderIds } from "@/lib/ucp/orders";
import { getTotal, formatAmount } from "@/lib/ucp/money";
import { orderStatus } from "@/lib/ucp/order-status";
import { orderNumberOf } from "@/lib/ucp/vendor";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import type { Order } from "@/lib/ucp/types";

export const dynamic = "force-dynamic";

export default async function OrdersPage() {
  const store = await currentStore();
  const ns = store.vendorNs;
  const ids = await readOrderIds(store);
  const orders = (
    await Promise.all(
      ids.map((id) =>
        getOrder(id).catch((e) => {
          rethrowControlFlow(e); // let the stale-token refresh redirect through
          return null;
        }),
      ),
    )
  ).filter((o): o is Order => o !== null);

  if (orders.length === 0) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16 text-center">
        <p className="text-5xl" aria-hidden>📦</p>
        <h1 className="mt-4 text-xl font-semibold text-gray-800">Užsakymų dar nėra</h1>
        <p className="mt-2 text-gray-500">Pateikti užsakymai bus rodomi čia.</p>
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
    <div className="mx-auto max-w-4xl px-4 py-6">
      <h1 className="mb-4 text-xl font-semibold text-gray-800">Mano užsakymai</h1>
      <ul className="space-y-3">
        {orders.map((o) => {
          const total = getTotal(o.totals)?.amount ?? 0;
          const itemCount = o.line_items.reduce((n, li) => n + li.quantity.total, 0);
          const st = orderStatus(o, ns);
          return (
            <li key={o.id}>
              <Link
                href={store.href(`/orders/${encodeURIComponent(o.id)}`)}
                className="flex items-center justify-between gap-4 rounded-xl border border-gray-100 bg-white p-4 transition hover:border-brand-200 hover:shadow-sm"
              >
                <div>
                  <p className="font-medium text-gray-800">
                    Užsakymas {orderNumberOf(o, ns) ?? o.label ?? `#${o.id.slice(0, 8)}`}
                  </p>
                  <p className="text-sm text-gray-500">{itemCount} prekės (-ių)</p>
                </div>
                <div className="flex items-center gap-4">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${st.className}`}>
                    {st.label}
                  </span>
                  <span className="font-semibold text-brand-800">
                    {formatAmount(total, o.currency)}
                  </span>
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
