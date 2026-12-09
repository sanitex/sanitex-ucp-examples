import { getOrder, readOrderIds } from "@/lib/ucp/orders";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import { PaymentResultView } from "@/components/PaymentResultView";

export const dynamic = "force-dynamic";

// Cookie-based result page (no id in the URL): shows the most-recently placed
// order. Used by the "refresh status" fallback and as the bank-link return URL
// when the merchant does NOT append the order id (Officeday returns to the
// return_url verbatim). ePromo appends "/{orderId}" → /payment-result/[id].
export default async function PaymentResultPage() {
  const store = await currentStore();
  const ids = await readOrderIds(store);
  const latestId = ids[0];
  const order = latestId
    ? await getOrder(latestId).catch((e) => {
        rethrowControlFlow(e); // let the stale-token refresh redirect through
        return null;
      })
    : null;

  return <PaymentResultView order={order} />;
}
