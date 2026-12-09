"use server";

// Server Actions for every mutation. Actions run in a request handler context,
// so they (like route handlers) may persist cookies — which is required for the
// rotating refresh token and for cart/order cookies. Actions POST to the page
// they were rendered on, so the middleware has already resolved the store.

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import {
  addToCart,
  emptyCart,
  forgetCurrentCart,
  removeFromCart,
  setCartDiscountCodes,
  setQuantity,
  type CartWrite,
} from "./ucp/cart";
import {
  completeCheckout,
  selectFulfillmentOption,
  setCheckoutDiscountCodes,
  updateCheckout,
} from "./ucp/checkout";
import { switchContext } from "./ucp/contexts";
import { removeFromWishlist, saveToWishlist } from "./ucp/wishlist";
import { getOrder, rememberOrderId } from "./ucp/orders";
import { ensureFreshSession, loginHref } from "./ucp/server";
import { getSession, setSessionCookie } from "./ucp/session";
import { currentStore } from "./ucp/store-context";
import { UcpAuthError, UcpError } from "./ucp/client";
import { env, isLocalDeployment } from "./ucp/env";
import { discountCodeMessageText, isDiscountCodeMessage } from "./ucp/messages";
import { describeRevision, refusalText } from "./ucp/quantity";
import { realAmountOf } from "./ucp/vendor";
import type { Buyer, CompletePaymentInstrument } from "./ucp/types";

export interface MutationResult {
  ok: boolean;
  message?: string;
  /** The merchant honoured the write but not as asked (see revisionNotice). */
  notice?: string;
}

/**
 * What to tell the buyer when the merchant answered with a different line than
 * we asked for — in the merchant's words (its message code), because the next
 * read of the cart is clean (the corrected line was stored) and this write is
 * the ONLY place the buyer can be told.
 */
async function revisionNotice(write: CartWrite, variantId: string, unit?: string): Promise<string | undefined> {
  if (!write.cart) return undefined;
  const line = write.cart.line_items?.find((li) => li.item.id === variantId);
  const real = realAmountOf(line, (await currentStore()).vendorNs);
  return describeRevision(write.requested, line?.quantity, write.cart.messages, variantId, real, unit);
}

async function revalidateCart() {
  const store = await currentStore();
  revalidatePath(store.href("/"), "layout"); // mini-cart lives in the shared header
  revalidatePath(store.href("/cart"));
}

// Turn a UCP error into a friendly Lithuanian message (cart operations).
function cartErrorMessage(e: unknown): string {
  if (e instanceof UcpError) {
    const refused = refusalText(e.code);
    if (refused) return refused;
    switch (e.code) {
      case "item_unavailable":
      case "out_of_stock":
        return "Prekė šiuo metu neprieinama.";
      case "eligibility_invalid":
        return "Prekės šiame pristatymo kontekste užsisakyti negalima.";
      default:
        return e.message || "Nepavyko atnaujinti krepšelio.";
    }
  }
  return "Nepavyko atnaujinti krepšelio.";
}

// ─── Wishlist ────────────────────────────────────────────────────────────

/** Save (`saved = true`) or remove a product on the active context's wishlist. */
export async function setWishlistedAction(productId: string, saved: boolean): Promise<MutationResult> {
  try {
    if (saved) await saveToWishlist(productId);
    else await removeFromWishlist(productId);
    const store = await currentStore();
    revalidatePath(store.href("/wishlist"));
    return { ok: true };
  } catch (e) {
    if (e instanceof UcpAuthError) return { ok: false, message: "Prisijunkite, kad galėtumėte išsaugoti prekes." };
    // A product the active context does not sell is refused with not_found.
    if (e instanceof UcpError && e.status === 404) return { ok: false, message: "Šiame kontekste ši prekė neparduodama." };
    return { ok: false, message: e instanceof UcpError && e.message ? e.message : "Nepavyko atnaujinti norų sąrašo." };
  }
}

// ─── Cart ────────────────────────────────────────────────────────────────

export async function addToCartAction(
  variantId: string,
  quantity = 1,
  unit?: string,
): Promise<MutationResult> {
  try {
    const write = await addToCart(variantId, quantity);
    await revalidateCart();
    return { ok: true, notice: await revisionNotice(write, variantId, unit) };
  } catch (e) {
    return { ok: false, message: cartErrorMessage(e) };
  }
}

export async function setQuantityAction(
  variantId: string,
  quantity: number,
  unit?: string,
): Promise<MutationResult> {
  try {
    const write = await setQuantity(variantId, quantity);
    await revalidateCart();
    return { ok: true, notice: await revisionNotice(write, variantId, unit) };
  } catch (e) {
    return { ok: false, message: cartErrorMessage(e) };
  }
}

export async function removeFromCartAction(
  variantId: string,
): Promise<MutationResult> {
  try {
    await removeFromCart(variantId);
    await revalidateCart();
    return { ok: true };
  } catch (e) {
    return { ok: false, message: cartErrorMessage(e) };
  }
}

export async function clearCartAction() {
  // emptyCart, not cancelCart: cancel only kills the UCP session handle while
  // the backend basket survives (B2B rows then resurrect into the next session);
  // the empty-set PUT deletes the rows for real.
  await emptyCart();
  await revalidateCart();
}

// ─── Discount codes (dev.ucp.shopping.discount — Officeday) ─────────────────

/**
 * Apply a code on the cart; an empty code clears them. A code the pricing
 * engine did not honour comes back as a message on a still-valid cart — we
 * surface that as the action's message so the form can show it inline.
 */
export async function applyCartDiscountAction(code: string): Promise<MutationResult> {
  const trimmed = code.trim();
  try {
    const cart = await setCartDiscountCodes(trimmed ? [trimmed] : []);
    await revalidateCart();
    const rejected = cart?.messages?.find(isDiscountCodeMessage);
    if (trimmed && rejected) return { ok: false, message: discountCodeMessageText(rejected) };
    return { ok: true };
  } catch (e) {
    return { ok: false, message: cartErrorMessage(e) };
  }
}

export async function applyCheckoutDiscountAction(
  checkoutId: string,
  code: string,
): Promise<MutationResult> {
  const trimmed = code.trim();
  const store = await currentStore();
  try {
    const checkout = await setCheckoutDiscountCodes(checkoutId, trimmed ? [trimmed] : []);
    revalidatePath(store.href(`/checkout/${checkoutId}`));
    const rejected = checkout.messages?.find(isDiscountCodeMessage);
    if (trimmed && rejected) return { ok: false, message: discountCodeMessageText(rejected) };
    return { ok: true };
  } catch (e) {
    return { ok: false, message: cartErrorMessage(e) };
  }
}

// ─── Checkout ──────────────────────────────────────────────────────────────

export async function saveBuyerAction(checkoutId: string, buyer: Buyer) {
  const store = await currentStore();
  await updateCheckout(checkoutId, { buyer });
  revalidatePath(store.href(`/checkout/${checkoutId}`));
}

export async function selectFulfillmentAction(
  checkoutId: string,
  groupId: string,
  optionId: string,
): Promise<MutationResult> {
  const store = await currentStore();
  try {
    await selectFulfillmentOption(checkoutId, groupId, optionId);
    revalidatePath(store.href(`/checkout/${checkoutId}`));
    return { ok: true };
  } catch (e) {
    return { ok: false, message: cartErrorMessage(e) };
  }
}

export interface CompleteResult {
  status: string;
  messages: { content?: string; type?: string }[];
  continueUrl?: string;
}

export async function completeCheckoutAction(
  checkoutId: string,
  instrument: CompletePaymentInstrument,
): Promise<CompleteResult> {
  const store = await currentStore();
  // Echo the advertised instrument `id` (checkout.payment.instruments[].id).
  // Bank link carries return_url — but the bank can't return to localhost (and
  // Officeday rejects non-public URLs outright), so we omit it there (it's UX
  // only; settlement is confirmed via GET order).
  const enriched: CompletePaymentInstrument = {
    ...instrument,
    ...(instrument.type === "bank_link" && !isLocalDeployment
      ? { return_url: `${env.appBaseUrl}${store.href("/payment-result")}` }
      : {}),
  };

  let result;
  try {
    result = await completeCheckout(checkoutId, enriched);
  } catch (e) {
    // Name the failure even when the merchant sent no prose: a code ("…out_of_stock",
    // "…backend_rejected") tells the buyer — and whoever reads the report — which
    // rule refused the order, where the generic line below tells nobody anything.
    // Prose, then the refusal code, then whatever the client itself could say — which for a bare 500
    // carries the method, the path and the status. A generic "try again" hides every one of those and
    // leaves nobody, buyer or engineer, able to tell what refused the order.
    const detail =
      e instanceof UcpError
        ? e.messages.find((m) => m.content)?.content ??
          (e.code ? `Pardavėjas atmetė užsakymą (${e.code}).` : e.message || undefined)
        : undefined;
    if (e instanceof UcpError) {
      console.error(
        `[complete] ${checkoutId} refused: status=${e.status} code=${e.code ?? "—"} message=${e.message}`,
      );
    }
    // The session was already completed (e.g. a retry) → the order exists; send
    // the buyer to their orders instead of showing an error.
    if (detail && /already (completing|completed)/i.test(detail)) {
      await forgetCurrentCart(store);
      redirect(store.href("/orders"));
    }
    return {
      status: "error",
      messages: [
        { content: detail ?? "Nepavyko apmokėti. Bandykite dar kartą arba kitą būdą.", type: "error" },
      ],
    };
  }

  if (result.order?.id) {
    await rememberOrderId(result.order.id);
  }

  // Escalation (e.g. bank-link redirect) → hand off to the merchant's continue_url.
  // The order is created but unpaid; its `${ns}.payment.status` reads "pending"
  // until the bank settles, so the order page reflects that on return.
  if (result.status === "requires_escalation" && result.continue_url) {
    redirect(result.continue_url);
  }

  if (result.status === "completed" && result.order?.id) {
    // Cart consumed by the order — forget only this context's cart.
    await forgetCurrentCart(store);
    redirect(store.href(`/orders/${encodeURIComponent(result.order.id)}?placed=1`));
  }

  return {
    status: result.status,
    messages: (result.messages ?? []).map((m) => ({ content: m.content, type: m.type })),
    continueUrl: result.continue_url,
  };
}

export async function reorderAction(orderId: string) {
  const store = await currentStore();
  const order = await getOrder(orderId);
  for (const li of order.line_items) {
    const qty = li.quantity.total || li.quantity.original || 1;
    if (qty > 0) await addToCart(li.item.id, qty).catch(() => {});
  }
  await revalidateCart();
  redirect(store.href("/cart"));
}

// ─── Identity context switch ─────────────────────────────────────────────

export async function switchContextAction(
  contextId: string,
  contextType: "b2c" | "b2b",
  contextLabel?: string,
  contextAddress?: string,
) {
  const store = await currentStore();
  const session = await getSession(store);
  if (!session) redirect(loginHref(store));
  const fresh = await ensureFreshSession(session, store);

  const outcome = await switchContext(store, contextId, fresh.access_token);

  if (outcome.kind === "consent") {
    // One-tap consent at the merchant, then it returns to our app.
    redirect(outcome.redirectTo);
  }

  const t = outcome.tokens;
  await setSessionCookie(
    {
      access_token: t.access_token,
      refresh_token: t.refresh_token ?? fresh.refresh_token,
      expires_at: Date.now() + t.expires_in * 1000,
      scope: t.scope,
      sub: fresh.sub,
      context_id: contextId,
      context_type: contextType,
      context_label: contextLabel,
      context_address: contextAddress,
    },
    store,
  );

  // Carts are tracked per context (see lib/ucp/cart.ts), so switching simply
  // re-selects the target context's cart — the previous context's cart is kept.
  revalidatePath(store.href("/"), "layout");
}
