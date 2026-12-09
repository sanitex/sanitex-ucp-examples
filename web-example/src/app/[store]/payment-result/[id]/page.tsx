import { getOrder } from "@/lib/ucp/orders";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import { PaymentResultView } from "@/components/PaymentResultView";

export const dynamic = "force-dynamic";

// The URL ePromo hands the bank for the bank-link return: it appends
// "/{orderId}" to the return_url (parity with the eshop's path-based result
// page), and EveryPay adds ?order_reference=…&payment_reference=…. Before this
// route existed, /payment-result/<id> 404'd and the buyer bounced to /search
// after a successful payment. We confirm the order by PULLING GET /orders/{id}
// with the id straight from the path — authoritative, no cookie needed.
export default async function PaymentResultByIdPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const order = await getOrder(decodeURIComponent(id)).catch((e) => {
    rethrowControlFlow(e); // let the stale-token refresh redirect through
    return null;
  });

  return <PaymentResultView order={order} />;
}
